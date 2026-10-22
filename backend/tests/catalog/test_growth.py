"""Long-tail catalog growth: quality floor, tag-first inserts, resumability, index refresh."""

import httpx
import pytest
from sqlalchemy import func, select, text

from hyperion.catalog.growth import (
    GrowthFloor,
    RedisSkipStore,
    grow_catalog,
    make_steamspy_tag_fetcher,
    refresh_catalog_index,
    select_candidates,
)
from hyperion.catalog.schemas import SteamSpyApp
from hyperion.catalog.tag_details import NoPublicTags
from hyperion.data_versions import get_catalog_version
from hyperion.ingestion.errors import SteamApiError
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_identity import CatalogGameIdentity

FLOOR = GrowthFloor(min_reviews=50, min_positive_ratio=0.6, min_tags=2)


def app(app_id: int, *, reviews: int = 200, ratio: float = 0.9, name: str | None = None):
    positive = round(reviews * ratio)
    label = f"Game {app_id}" if name is None else name
    return SteamSpyApp(app_id, label, positive, reviews - positive, 1_000, 60)


async def pages(*batches):
    for number, batch in enumerate(batches):
        yield number, list(batch)


class Tags:
    """Deterministic stand-in for the paced SteamSpy appdetails call."""

    def __init__(self, table):
        self.table = table
        self.calls = []

    async def __call__(self, app_id):
        self.calls.append(app_id)
        value = self.table.get(app_id, {"Indie": 10, "Action": 5})
        if isinstance(value, BaseException):
            raise value
        return value


class MemorySkip:
    def __init__(self, ids=()):
        self.ids = set(ids)

    async def load(self):
        return set(self.ids)

    async def add(self, app_ids):
        self.ids.update(app_ids)


# --- quality floor -----------------------------------------------------------------------


def test_floor_requires_reviews_and_positive_ratio():
    assert FLOOR.admits(app(1, reviews=50, ratio=0.6))
    assert not FLOOR.admits(app(2, reviews=49))
    assert not FLOOR.admits(app(3, reviews=500, ratio=0.59))


def test_floor_rejects_empty_names_and_obvious_non_games():
    for name in (
        "",
        "   ",
        "Hades Soundtrack",
        "Hades - Original Soundtrack",
        "Hades OST",
        "Hades Demo",
        "Hades Playtest",
        "Hades Dedicated Server",
        "Hades Art Book",
        "Hades Season Pass",
    ):
        assert not FLOOR.admits(app(9, name=name)), name
    assert FLOOR.admits(app(9, name="Soundstage Odyssey"))
    assert FLOOR.admits(app(9, name="Demon's Souls"))


def test_floor_tag_minimum_counts_distinct_tag_names():
    assert FLOOR.admits_tags({"Indie": 5, "Action": 1})
    assert not FLOOR.admits_tags({"Indie": 5})
    assert not FLOOR.admits_tags({})


def test_select_candidates_orders_by_reviews_and_excludes_known_ids():
    apps = [app(1, reviews=60), app(2, reviews=900), app(3, reviews=10), app(4, reviews=300)]
    chosen = select_candidates(apps, floor=FLOOR, known={4})
    assert [a.app_id for a in chosen] == [2, 1]


def test_select_candidates_is_deterministic_for_equal_reviews_and_duplicate_ids():
    apps = [app(7, reviews=100), app(5, reviews=100), app(7, reviews=100)]
    assert [a.app_id for a in select_candidates(apps, floor=FLOOR, known=set())] == [5, 7]


# --- paced tag fetcher -------------------------------------------------------------------


async def test_tag_fetcher_returns_vote_counts_and_waits_between_requests():
    slept = []

    async def sleep(seconds):
        slept.append(seconds)

    def handler(request):
        assert request.url.params["request"] == "appdetails"
        return httpx.Response(200, json={"tags": {"Indie": 4, "Action": 2}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetch = make_steamspy_tag_fetcher(client, delay_s=1.1, sleep=sleep)
        assert await fetch(620) == {"Indie": 4, "Action": 2}
        assert await fetch(621) == {"Indie": 4, "Action": 2}
    assert slept == [1.1, 1.1]


async def test_tag_fetcher_treats_steamspy_zero_as_no_tags_and_rejects_malformed():
    bodies = iter([{"tags": 0}, {"tags": {"Indie": -1}}, {"name": "no tags key"}, {"tags": []}])

    def handler(request):
        return httpx.Response(200, json=next(bodies))

    async def no_sleep(seconds):
        return None

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetch = make_steamspy_tag_fetcher(client, delay_s=0, sleep=no_sleep)
        assert await fetch(1) == {}
        with pytest.raises(SteamApiError):
            await fetch(2)
        with pytest.raises(SteamApiError):
            await fetch(3)
        with pytest.raises(NoPublicTags):  # SteamSpy's empty-list answer for "no tags"
            await fetch(4)


async def test_tag_fetcher_rejects_native_ids_before_any_request():
    def handler(request):
        raise AssertionError("no request may be sent")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetch = make_steamspy_tag_fetcher(client, delay_s=0)
        with pytest.raises(ValueError):
            await fetch(-10)


# --- grow_catalog ------------------------------------------------------------------------


async def test_rows_are_inserted_complete_with_tags_and_no_invented_metadata(db_factory):
    tags = Tags({10: {"Indie": 9, "Puzzle": 3}})
    async with db_factory() as session:
        before = await get_catalog_version(session)
    result = await grow_catalog(
        db_factory,
        pages(
            [
                app(10, reviews=400),
                app(11, reviews=300),
                app(12, reviews=20),  # below the floor: never fetched, never stored
            ]
        ),
        tags,
        MemorySkip(),
        floor=FLOOR,
        limit=100,
    )
    assert (result.eligible, result.attempted, result.inserted) == (2, 2, 2)
    assert tags.calls == [10, 11]
    async with db_factory() as session:
        rows = {r.app_id: r for r in (await session.scalars(select(CatalogGame))).all()}
        assert set(rows) == {10, 11}
        row = rows[10]
        assert row.tags == {"Indie": 9, "Puzzle": 3}
        assert (row.positive, row.negative) == (360, 40)
        assert row.metadata_status == "ready"
        assert row.canonical_input_hash
        # Nothing is fabricated: no vector, no HLTB, no platform, no canonical id yet.
        assert row.embedding is None and row.embedding_input_hash is None
        assert row.hltb_main_hours is None and row.igdb_game_id is None
        assert row.platforms == []
        assert await session.scalar(select(func.count()).select_from(CatalogGameIdentity)) == 2
        assert await get_catalog_version(session) != before


async def test_tagless_and_malformed_apps_are_skip_listed_not_stored(db_factory):
    tags = Tags({20: {}, 21: {"Indie": 1}, 22: SteamApiError("missing public app tags")})
    skip = MemorySkip()
    result = await grow_catalog(
        db_factory,
        pages([app(20), app(21), app(22), app(23)]),
        tags,
        skip,
        floor=FLOOR,
        limit=100,
    )
    assert (result.inserted, result.no_tags, result.failed) == (1, 3, 0)
    assert skip.ids == {20, 21, 22}
    async with db_factory() as session:
        assert set(await session.scalars(select(CatalogGame.app_id))) == {23}
    # The next run never spends a request on a skip-listed id.
    again = Tags({})
    await grow_catalog(
        db_factory, pages([app(20), app(21), app(22)]), again, skip, floor=FLOOR, limit=100
    )
    assert again.calls == []


async def test_transient_failures_are_not_skip_listed_and_retry_next_run(db_factory):
    skip = MemorySkip()
    flaky = Tags({30: httpx.ConnectError("synthetic")})
    result = await grow_catalog(
        db_factory, pages([app(30), app(31)]), flaky, skip, floor=FLOOR, limit=100
    )
    assert (result.inserted, result.failed, result.no_tags) == (1, 1, 0)
    assert skip.ids == set()
    healthy = Tags({})
    await grow_catalog(db_factory, pages([app(30), app(31)]), healthy, skip, floor=FLOOR, limit=100)
    assert healthy.calls == [30]  # 31 already stored, only the failed id is retried


async def test_consecutive_failures_abort_the_run_without_further_requests(db_factory):
    boom = httpx.ConnectError("synthetic")
    tags = Tags({i: boom for i in range(40, 60)})
    result = await grow_catalog(
        db_factory,
        pages([app(i, reviews=1000 - i) for i in range(40, 60)]),
        tags,
        MemorySkip(),
        floor=FLOOR,
        limit=100,
        max_consecutive_failures=3,
    )
    assert result.aborted is True
    assert len(tags.calls) == 3 and result.inserted == 0


async def test_a_success_resets_the_failure_streak(db_factory):
    boom = httpx.ConnectError("synthetic")
    tags = Tags({50: boom, 51: boom, 53: boom, 54: boom})
    result = await grow_catalog(
        db_factory,
        pages([app(i, reviews=1000 - i) for i in range(50, 56)]),
        tags,
        MemorySkip(),
        floor=FLOOR,
        limit=100,
        max_consecutive_failures=3,
    )
    # fail, fail, ok, fail, fail, ok: never three in a row.
    assert result.aborted is False
    assert (result.inserted, result.failed, result.attempted) == (2, 4, 6)


async def test_limit_bounds_requests_and_takes_best_reviewed_first(db_factory):
    tags = Tags({})
    result = await grow_catalog(
        db_factory,
        pages([app(60, reviews=100), app(61, reviews=900), app(62, reviews=500)]),
        tags,
        MemorySkip(),
        floor=FLOOR,
        limit=2,
    )
    assert tags.calls == [61, 62]
    assert result.attempted == 2 and result.candidates == 3


async def test_existing_rows_are_never_refetched_or_modified(db_factory):
    async with db_factory() as session, session.begin():
        session.add(
            CatalogGame(
                app_id=70,
                name="Existing",
                tags={"RPG": 1},
                positive=1,
                negative=0,
                hltb_main_hours=12.5,
                canonical_input_hash="keep",
            )
        )
    tags = Tags({})
    await grow_catalog(
        db_factory, pages([app(70, reviews=999), app(71)]), tags, MemorySkip(), floor=FLOOR, limit=9
    )
    assert tags.calls == [71]
    async with db_factory() as session:
        row = await session.get(CatalogGame, 70)
        assert (row.name, row.tags, row.positive, row.hltb_main_hours) == (
            "Existing",
            {"RPG": 1},
            1,
            12.5,
        )


async def test_interrupted_run_keeps_committed_batches_and_resumes_without_refetching(db_factory):
    class Interrupt(Exception):
        pass

    table = {i: {"Indie": 1, "Action": 1} for i in range(80, 86)}
    table[84] = Interrupt("synthetic stop")
    batch = [app(i, reviews=1000 - i) for i in range(80, 86)]
    first = Tags(table)
    with pytest.raises(Interrupt):
        await grow_catalog(
            db_factory, pages(batch), first, MemorySkip(), floor=FLOOR, limit=100, commit_every=2
        )
    async with db_factory() as session:
        stored = set(await session.scalars(select(CatalogGame.app_id)))
    assert stored == {80, 81, 82, 83}  # two committed batches survive; the partial one is lost
    second = Tags({})
    await grow_catalog(
        db_factory, pages(batch), second, MemorySkip(), floor=FLOOR, limit=100, commit_every=2
    )
    assert second.calls == [84, 85]


async def test_dry_run_counts_candidates_but_fetches_and_writes_nothing(db_factory):
    tags = Tags({})
    result = await grow_catalog(
        db_factory,
        pages([app(90), app(91), app(92, reviews=5)]),
        tags,
        MemorySkip(),
        floor=FLOOR,
        limit=100,
        dry_run=True,
    )
    assert (result.scanned, result.eligible, result.candidates) == (3, 2, 2)
    assert tags.calls == [] and result.attempted == 0 and result.inserted == 0
    async with db_factory() as session:
        assert await session.scalar(select(func.count()).select_from(CatalogGame)) == 0


# --- skip store --------------------------------------------------------------------------


async def test_redis_skip_store_round_trips_and_expires():
    from fakeredis.aioredis import FakeRedis

    redis = FakeRedis(decode_responses=True)
    store = RedisSkipStore(redis, ttl_s=3600)
    assert await store.load() == set()
    await store.add([5, 6])
    await store.add([])
    await store.add([6, 7])
    assert await store.load() == {5, 6, 7}
    assert 0 < await redis.ttl(RedisSkipStore.KEY) <= 3600
    await redis.aclose()


# --- index refresh -----------------------------------------------------------------------


async def test_refresh_reports_aggregate_index_state_and_analyzes(db_factory):
    async with db_factory() as session, session.begin():
        session.add_all(
            [
                CatalogGame(app_id=100, name="A", tags={"Indie": 1, "Action": 1}),
                CatalogGame(app_id=101, name="B", tags={"Indie": 1}),
                CatalogGame(app_id=102, name="C", tags={"Indie": 1, "Rare": 1}),
                CatalogGame(app_id=103, name="Untagged"),
            ]
        )
    async with db_factory() as session, session.begin():
        report = await refresh_catalog_index(session)
    assert report["catalog_rows"] == 4
    assert report["tagged_rows"] == 3
    assert report["embedded_rows"] == 0
    assert report["distinct_tags"] == 3
    assert report["idf_at_floor"] + report["idf_at_ceiling"] <= report["distinct_tags"]
    assert report["catalog_version"] == await _version(db_factory)
    async with db_factory() as session:
        # ANALYZE is what refreshes the planner's row estimate.
        reltuples = await session.scalar(
            text("SELECT reltuples::int FROM pg_class WHERE relname = 'catalog_games'")
        )
    assert reltuples == 4


async def _version(db_factory):
    async with db_factory() as session:
        return await get_catalog_version(session)


# --- CLI ---------------------------------------------------------------------------------


def test_grow_cli_is_bounded_by_default_and_floor_defaults_match_the_module():
    from hyperion.catalog.__main__ import _build_parser

    parser = _build_parser()
    args = parser.parse_args(["grow"])
    floor = GrowthFloor()
    assert (args.min_reviews, args.min_positive, args.min_tags) == (
        floor.min_reviews,
        floor.min_positive_ratio,
        floor.min_tags,
    )
    assert 0 < args.limit <= 10_000 and args.delay >= 1.0 and not args.dry_run
    tuned = parser.parse_args(["grow", "--limit", "50", "--dry-run", "--min-reviews", "10"])
    assert (tuned.limit, tuned.dry_run, tuned.min_reviews) == (50, True, 10)


def test_refresh_index_cli_takes_no_arguments():
    from hyperion.catalog.__main__ import _build_parser

    assert _build_parser().parse_args(["refresh-index"]).command == "refresh-index"
