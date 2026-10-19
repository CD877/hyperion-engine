# ruff: noqa: F811
from dataclasses import replace
from uuid import uuid4

from tests.data.test_runs import AT, FEATURE, generated_run, run_setup, save  # noqa: F401

from hyperion.catalog.feature_contracts import StoreLink
from hyperion.catalog.store import ensure_public_features
from hyperion.models.catalog_game import CatalogGame
from hyperion.private_api_contract import EventCreate, RunCreate
from hyperion.recommender.contracts import RunContext


async def test_native_saved_run_metadata_event_replay_and_historical_context(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.recommendation_events.service import list_run_events, record_event
    from hyperion.recommendation_runs.compatibility import recommendations
    from hyperion.recommendation_runs.repository import read_saved_content

    feature = replace(
        FEATURE,
        app_id=-730,
        catalog_id="playstation:test-game",
        platforms=("PS5",),
        store_links=(
            StoreLink("playstation", "https://www.playstation.com/en-us/games/astro-bot/"),
        ),
        reviews=0,
        positive_ratio=None,
    )
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=-730, name=feature.name, catalog_id=feature.catalog_id, platforms=["PS5"]
            )
        )
        await session.flush()
        await ensure_public_features(session, (feature,))
    generated = replace(
        generated_run,
        items=tuple(replace(item, app_id=-730) for item in generated_run.items),
        candidate_snapshot=tuple(
            replace(trace, app_id=-730, feature_hash=feature.feature_hash)
            for trace in generated_run.candidate_snapshot
        ),
        lead_app_id=-730,
        owned_app_ids=(-730,),
    )

    async def loader(*args, **kwargs):
        captured = await run_setup(*args, **kwargs)
        return replace(
            captured,
            ranking=replace(
                captured.ranking,
                current_owned_app_ids=frozenset(),
                playstation_app_ids=frozenset({-730}),
            ),
        )

    result = await save(
        db_factory,
        loader,
        generated,
        account_generations,
        request=RunCreate(
            request_id=uuid4(), mode="playstyle", context=RunContext(platform="playstation")
        ),
    )
    run = result.run
    item = run.items[0]
    assert item.catalog_id == "playstation:test-game"
    assert item.platforms == ["PS5"] and item.steam_app_id is None
    assert item.cover_url is None and item.store_links[0].provider == "playstation"
    event = EventCreate(event_id=uuid4(), impression_id=item.impression_id, kind="intended_play")
    async with db_factory.begin() as session:
        first = await record_event(
            session, 101, run.run_id, event, AT, expected_auth_generation=account_generations[101]
        )
        again = await record_event(
            session, 101, run.run_id, event, AT, expected_auth_generation=account_generations[101]
        )
        assert first.created and not again.created
        assert (
            await list_run_events(
                session, 101, run.run_id, expected_auth_generation=account_generations[101]
            )
        )[0].app_id == -730
        row = await session.get(RecommendationRun, run.run_id)
        stored = await read_saved_content(session, row)
        cards = await recommendations(session, stored, limit=1)
        assert cards[0]["cover_url"] is None
        assert cards[0]["steam_app_id"] is None


async def test_pre_platform_saved_content_is_read_without_rewriting_history(
    db_factory, account_generations, run_setup, generated_run
):
    from copy import deepcopy

    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.recommendation_runs.repository import read_content

    result = await save(db_factory, run_setup, generated_run, account_generations)
    async with db_factory() as session:
        row = await session.get(RecommendationRun, result.run.run_id)
        content = deepcopy(row.content)
        content["run"]["context"].pop("platform")
        content["generation_key"]["context"].pop("platform")
        for group in (content["run"]["items"], content["run"]["owned"], [content["run"]["lead"]]):
            for item in group:
                for field in (
                    "catalog_id",
                    "platforms",
                    "store_links",
                    "cover_url",
                    "steam_app_id",
                ):
                    item.pop(field)
        row.content = content
        original = deepcopy(content)
        historical = read_content(row)
        assert historical.run.context.platform == "all"
        assert historical.run.items[0].catalog_id is None
        assert historical.generation_key.normalized_key == row.cache_key
        assert row.content == original
