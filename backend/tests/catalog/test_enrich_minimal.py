"""Owned minimal catalog identities get real public metadata; a provider miss stays minimal."""

import math

import httpx
import numpy as np
import pytest
from sqlalchemy import select

from hyperion.catalog import embedder
from hyperion.catalog.encoder import ENCODER_VERSION
from hyperion.catalog.enrich_minimal import (
    EnrichMinimalResult,
    enrich_minimal_owned,
    minimal_report,
    parse_store_tags,
)
from hyperion.catalog.feature_contracts import make_encoder_input
from hyperion.catalog.schemas import steam_cover_url
from hyperion.data_versions import get_catalog_version
from hyperion.ingestion.errors import ProviderUnavailable, SteamApiError
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.sync.budget import ProviderBudget

OWNER = 101
FIGHTER, SECOND, UNOWNED, READY, NATIVE = 1001, 1002, 1003, 1004, -1005


@pytest.fixture(autouse=True)
def no_shared_budget(monkeypatch):
    """Pacing is the shared Redis bucket's job; these tests only need it to admit."""

    async def admit(self):
        return None

    monkeypatch.setattr(ProviderBudget, "acquire", admit)


def store_entry(genres=(), categories=(), *, success=True):
    if not success:
        return {"success": False}
    return {
        "success": True,
        "data": {
            "type": "game",
            "genres": [{"id": str(i), "description": g} for i, g in enumerate(genres)],
            "categories": [{"id": i, "description": c} for i, c in enumerate(categories)],
        },
    }


class Providers:
    """Routes SteamSpy and store requests; records which (host, app) pairs were asked."""

    def __init__(self, spy=None, store=None):
        self.spy = spy or {}
        self.store = store or {}
        self.seen = []

    def transport(self):
        return httpx.MockTransport(self.handle)

    async def handle(self, request):
        if request.url.host == "steamspy.com":
            app = int(request.url.params["appid"])
            self.seen.append(("steamspy", app))
            reply = self.spy.get(app, [])
        elif request.url.host == "store.steampowered.com":
            assert request.url.params["l"] == "english"
            app = int(request.url.params["appids"])
            self.seen.append(("store", app))
            reply = self.store.get(app, store_entry(success=False))
            if not isinstance(reply, int):
                reply = {str(app): reply}
        else:  # pragma: no cover - any other destination is a bug
            raise AssertionError(f"unexpected host {request.url.host}")
        if isinstance(reply, int):
            return httpx.Response(reply)
        return httpx.Response(
            200, json={"tags": reply} if request.url.host == "steamspy.com" else reply
        )

    def asked(self, host):
        return sorted(app for h, app in self.seen if h == host)


async def seed(factory, *, minimal=(), ready=(), owned=()):
    async with factory.begin() as session:
        for app_id in minimal:
            name = f"Minimal {app_id}"
            session.add(
                CatalogGame(
                    app_id=app_id,
                    name=name,
                    metadata_status="minimal",
                    canonical_input_hash=make_encoder_input(name, ()).input_hash,
                )
            )
        for app_id in ready:
            name = f"Ready {app_id}"
            tags = {"Strategy": 5}
            stamp = make_encoder_input(name, tags).input_hash
            session.add(
                CatalogGame(
                    app_id=app_id,
                    name=name,
                    tags=tags,
                    metadata_status="ready",
                    canonical_input_hash=stamp,
                    embedding_input_hash=stamp,
                    embedding_encoder_version=ENCODER_VERSION,
                    embedding=[1.0] + [0.0] * 383,
                )
            )
        for app_id in owned:
            session.add(OwnedGame(steam_id=OWNER, app_id=app_id))


async def load(factory, app_id):
    async with factory() as session:
        return await session.get(CatalogGame, app_id)


def counts(result):
    return (result.eligible, result.enriched, result.missed, result.failed)


async def test_owned_minimal_row_gets_spy_tags_cover_and_ready(db_factory):
    await seed(db_factory, minimal=[FIGHTER], owned=[FIGHTER])
    providers = Providers(spy={FIGHTER: {"Fighting": 900, "2D Fighter": 500}})
    async with db_factory() as session:
        before = await get_catalog_version(session)

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert isinstance(result, EnrichMinimalResult)
    assert counts(result) == (1, 1, 0, 0)
    row = await load(db_factory, FIGHTER)
    assert row.metadata_status == "ready"
    assert row.tags == {"Fighting": 900, "2D Fighter": 500}
    assert row.cover_url == steam_cover_url(FIGHTER)
    assert row.canonical_input_hash == make_encoder_input(row.name, row.tags).input_hash
    assert providers.asked("store") == []  # SteamSpy tags are enough; no second provider call
    async with db_factory() as session:
        assert await get_catalog_version(session) != before


async def test_spy_with_no_tags_falls_back_to_store_genres_and_play_modes(db_factory):
    await seed(db_factory, minimal=[FIGHTER], owned=[FIGHTER])
    providers = Providers(
        spy={FIGHTER: []},  # SteamSpy's real "no tags" answer is an empty list
        store={
            FIGHTER: store_entry(
                genres=["Action", "Indie"],
                categories=[
                    "Single-player",
                    "PvP",
                    "Steam Achievements",
                    "Full controller support",
                ],
            )
        },
    )

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (1, 1, 0, 0)
    row = await load(db_factory, FIGHTER)
    assert row.metadata_status == "ready"
    # Genres and play-mode categories only; store feature flags are not taste.
    assert row.tags == {"Action": 1, "Indie": 1, "Singleplayer": 1, "PvP": 1}
    assert row.cover_url == steam_cover_url(FIGHTER)


async def test_provider_miss_leaves_row_minimal_and_untouched(db_factory):
    await seed(db_factory, minimal=[FIGHTER], owned=[FIGHTER])
    providers = Providers(spy={FIGHTER: []}, store={FIGHTER: store_entry(success=False)})
    original = await load(db_factory, FIGHTER)
    async with db_factory() as session:
        before = await get_catalog_version(session)

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (1, 0, 1, 0)
    row = await load(db_factory, FIGHTER)
    assert row.metadata_status == "minimal"
    assert row.tags == {} and row.cover_url == ""
    assert row.canonical_input_hash == original.canonical_input_hash
    assert row.updated_at == original.updated_at
    async with db_factory() as session:
        assert await get_catalog_version(session) == before


async def test_store_page_with_no_genres_or_modes_is_a_miss(db_factory):
    await seed(db_factory, minimal=[FIGHTER], owned=[FIGHTER])
    providers = Providers(
        spy={FIGHTER: []}, store={FIGHTER: store_entry(categories=["Steam Cloud"])}
    )

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (1, 0, 1, 0)
    assert (await load(db_factory, FIGHTER)).metadata_status == "minimal"


async def test_unowned_ready_and_native_rows_are_never_requested_or_changed(db_factory):
    await seed(
        db_factory,
        minimal=[FIGHTER, UNOWNED, NATIVE],
        ready=[READY],
        owned=[FIGHTER, READY, NATIVE],
    )
    providers = Providers(spy={FIGHTER: {"Fighting": 9}, UNOWNED: {"RPG": 9}, READY: {"Racing": 9}})
    ready_before = await load(db_factory, READY)

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (1, 1, 0, 0)
    assert providers.asked("steamspy") == [FIGHTER]
    assert providers.asked("store") == []
    unowned = await load(db_factory, UNOWNED)
    assert (unowned.metadata_status, unowned.tags, unowned.cover_url) == ("minimal", {}, "")
    native = await load(db_factory, NATIVE)
    assert (native.metadata_status, native.tags) == ("minimal", {})
    ready = await load(db_factory, READY)
    assert ready.tags == ready_before.tags == {"Strategy": 5}
    assert list(ready.embedding) == list(ready_before.embedding)


async def test_withdrawn_owned_row_is_never_requested_or_changed(db_factory):
    await seed(db_factory, ready=[READY], owned=[READY])
    async with db_factory.begin() as session:
        (await session.get(CatalogGame, READY)).metadata_status = "withdrawn"
    providers = Providers(spy={READY: {"Racing": 9}})

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (0, 0, 0, 0)
    assert providers.seen == []
    row = await load(db_factory, READY)
    assert (row.metadata_status, row.tags) == ("withdrawn", {"Strategy": 5})


async def test_transient_provider_failure_keeps_row_minimal_and_a_rerun_finishes(db_factory):
    await seed(db_factory, minimal=[FIGHTER, SECOND], owned=[FIGHTER, SECOND])
    providers = Providers(spy={FIGHTER: 403, SECOND: {"Strategy": 4}})

    first = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(first) == (2, 1, 0, 1)
    assert (await load(db_factory, FIGHTER)).metadata_status == "minimal"
    assert (await load(db_factory, SECOND)).metadata_status == "ready"

    providers.spy[FIGHTER] = {"Fighting": 7}
    second = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(second) == (1, 1, 0, 0)  # resumes with the one row still minimal
    assert (await load(db_factory, FIGHTER)).tags == {"Fighting": 7}


async def test_spy_failure_never_falls_back_to_thinner_store_genres(db_factory):
    await seed(db_factory, minimal=[FIGHTER], owned=[FIGHTER])
    providers = Providers(spy={FIGHTER: 403}, store={FIGHTER: store_entry(genres=["Action"])})

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (1, 0, 0, 1)
    assert providers.asked("store") == []
    assert (await load(db_factory, FIGHTER)).metadata_status == "minimal"


async def test_existing_tags_are_kept_when_providers_have_nothing_newer(db_factory):
    await seed(db_factory, minimal=[FIGHTER], owned=[FIGHTER])
    async with db_factory.begin() as session:
        game = await session.get(CatalogGame, FIGHTER)
        game.tags = {"Fighting": 3}
    providers = Providers(spy={FIGHTER: []}, store={FIGHTER: store_entry(genres=["Action"])})

    result = await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert counts(result) == (1, 1, 0, 0)
    row = await load(db_factory, FIGHTER)
    assert row.metadata_status == "ready" and row.tags == {"Fighting": 3}
    assert providers.asked("store") == []


async def test_limit_bounds_the_run(db_factory):
    await seed(db_factory, minimal=[FIGHTER, SECOND], owned=[FIGHTER, SECOND])
    providers = Providers(spy={FIGHTER: {"Fighting": 1}, SECOND: {"Strategy": 1}})

    result = await enrich_minimal_owned(db_factory, limit=1, _transport=providers.transport())

    assert counts(result) == (1, 1, 0, 0)
    assert providers.asked("steamspy") == [FIGHTER]
    assert (await load(db_factory, SECOND)).metadata_status == "minimal"


async def test_unavailable_shared_budget_aborts_instead_of_failing_every_row(
    db_factory, monkeypatch
):
    async def refuse(self):
        raise ProviderUnavailable("provider_unavailable")

    monkeypatch.setattr(ProviderBudget, "acquire", refuse)
    await seed(db_factory, minimal=[FIGHTER, SECOND], owned=[FIGHTER, SECOND])
    providers = Providers()

    with pytest.raises(ProviderUnavailable):
        await enrich_minimal_owned(db_factory, _transport=providers.transport())

    assert providers.seen == []
    assert (await load(db_factory, FIGHTER)).metadata_status == "minimal"


async def test_report_counts_without_provider_access(db_factory):
    await seed(
        db_factory,
        minimal=[FIGHTER, SECOND, UNOWNED, NATIVE],
        ready=[READY],
        owned=[FIGHTER, SECOND, READY, NATIVE],
    )
    async with db_factory() as session:
        assert await minimal_report(session) == {"minimal_owned": 2, "minimal_total": 4}


async def test_embed_rebuilds_only_the_enriched_row(db_factory, monkeypatch):
    await seed(db_factory, minimal=[FIGHTER], ready=[READY], owned=[FIGHTER, READY])
    providers = Providers(spy={FIGHTER: {"Fighting": 9}})
    ready_before = await load(db_factory, READY)
    await enrich_minimal_owned(db_factory, _transport=providers.transport())
    assert (await load(db_factory, FIGHTER)).embedding is None

    class Encoder:
        def encode(self, texts, **_):
            return np.full((len(texts), 384), 1 / math.sqrt(384))

    monkeypatch.setattr(embedder, "load_encoder", lambda: Encoder())
    async with db_factory.begin() as session:
        result = await embedder.embed_catalog(session)

    assert result.total == 1
    row = await load(db_factory, FIGHTER)
    stamp = make_encoder_input(row.name, row.tags).input_hash
    assert row.embedding is not None
    assert (row.canonical_input_hash, row.embedding_input_hash) == (stamp, stamp)
    assert row.embedding_encoder_version == ENCODER_VERSION
    untouched = await load(db_factory, READY)
    assert list(untouched.embedding) == list(ready_before.embedding)
    async with db_factory() as session:
        rows = (await session.scalars(select(CatalogGame.app_id))).all()
    assert sorted(rows) == [FIGHTER, READY]


async def test_empty_tag_list_is_a_distinct_failed_unit_for_other_callers():
    from hyperion.catalog.tag_details import NoPublicTags, _fetch_tags

    replies = [{"tags": []}, {"tags": "RPG"}]

    async def handler(request):
        return httpx.Response(200, json=replies.pop(0))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(NoPublicTags):
            await _fetch_tags(client, 1)
        with pytest.raises(SteamApiError) as other:
            await _fetch_tags(client, 1)
    assert not isinstance(other.value, NoPublicTags)


def test_store_parse_keeps_genres_and_play_mode_categories_only():
    payload = {"7": store_entry(["RPG", "Free To Play"], ["Co-op", "Online Co-op", "Steam Cloud"])}
    assert parse_store_tags(payload, 7) == {
        "RPG": 1,
        "Free To Play": 1,
        "Co-op": 1,
        "Online Co-Op": 1,
    }
    assert parse_store_tags({"7": store_entry(success=False)}, 7) == {}
    assert parse_store_tags({"7": {"success": True, "data": {}}}, 7) == {}


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"7": None},
        {"7": {"success": "yes"}},
        {"7": {"success": True}},
        {"7": {"success": True, "data": {"genres": "Action"}}},
        {"7": {"success": True, "data": {"genres": [{"description": 5}]}}},
        {"7": {"success": True, "data": {"categories": [None]}}},
    ],
)
def test_store_parse_rejects_malformed_payloads(payload):
    with pytest.raises(SteamApiError):
        parse_store_tags(payload, 7)


def test_cli_exposes_check_and_limit():
    from hyperion.catalog.__main__ import _build_parser

    args = _build_parser().parse_args(["enrich-minimal", "--limit", "5"])
    assert (args.command, args.limit, args.check) == ("enrich-minimal", 5, False)
    assert _build_parser().parse_args(["enrich-minimal", "--check"]).check is True
