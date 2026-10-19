"""Pure extraction tests for the live cited-titles envelope lookup."""

from datetime import UTC, datetime
from uuid import UUID

from hyperion.private_api_contract import OWNERSHIP_LABELS, ItemOut, RunOut, VersionsOut
from hyperion.recommendation_runs.service import _cited_source_features
from hyperion.recommender.contracts import RunContext


def _run(explanations: list[dict[str, object]]) -> RunOut:
    items = [
        ItemOut(
            impression_id=UUID(int=100 + index),
            app_id=10 + index,
            name=f"Candidate {index}",
            rank=index + 1,
            pool="owned",
            ownership_label=OWNERSHIP_LABELS["owned"],
            verdict=None,
            shown_reason="why",
            reasons=["why"],
            explanation=explanation,
            section=None,
            context_assessments=(),
        )
        for index, explanation in enumerate(explanations)
    ]
    now = datetime(2026, 10, 17, tzinfo=UTC)
    return RunOut(
        run_id=UUID(int=1),
        created_at=now,
        as_of=now,
        mode="similar",
        scope="library",
        context=RunContext(),
        versions=VersionsOut(),
        items=items,
        lead=items[0] if items else None,
        alternatives=[],
        owned=items,
        discovery=[],
        unknown=[],
        notes=[],
        context_assessments=(),
    )


def test_extracts_only_verified_source_feature_links() -> None:
    run = _run(
        [
            {
                "facts": [
                    {
                        "kind": "played_tag_overlap",
                        "detail": {
                            "source_features": [
                                {"app_id": 440, "feature_hash": "a" * 64},
                                {"app_id": 570, "feature_hash": "b" * 64},
                                {"app_id": "bad", "feature_hash": "c" * 64},
                                {"app_id": -1, "feature_hash": "d" * 64},
                                {"app_id": 0, "feature_hash": "invalid"},
                                "not-a-mapping",
                            ]
                        },
                    },
                    {"kind": "explicit_interest", "detail": {"facet": "rpg"}},
                    "not-a-mapping",
                ]
            },
            {"facts": "not-a-list"},
            {},
        ]
    )
    assert _cited_source_features(run) == {440: "a" * 64, 570: "b" * 64, -1: "d" * 64}


def test_extraction_is_bounded() -> None:
    links = [{"app_id": app, "feature_hash": "e" * 64} for app in range(1, 400)]
    run = _run([{"facts": [{"detail": {"source_features": links}}]}])
    assert len(_cited_source_features(run)) == 200


async def test_resolves_titles_only_for_exact_feature_matches(db_session) -> None:
    from hyperion.catalog.feature_contracts import CatalogFeatureData
    from hyperion.models.catalog_feature import CatalogFeature
    from hyperion.models.catalog_game import CatalogGame
    from hyperion.recommendation_runs.service import _cited_titles

    portal = CatalogFeatureData(440, "Portal 2", (("Puzzle", 5),), (), 100, 0.9, None)
    dota = CatalogFeatureData(570, "Dota 2", (("MOBA", 5),), (), 100, 0.9, None)
    for feature in (portal, dota):
        db_session.add(CatalogGame(app_id=feature.app_id, name=feature.name))
    await db_session.flush()
    for feature in (portal, dota):
        db_session.add(CatalogFeature(feature_hash=feature.feature_hash, **feature.to_payload()))
    await db_session.flush()
    run = _run(
        [
            {
                "facts": [
                    {
                        "detail": {
                            "source_features": [
                                {"app_id": 440, "feature_hash": portal.feature_hash},
                                # A link whose hash belongs to a different app never resolves.
                                {"app_id": 570, "feature_hash": portal.feature_hash},
                                {"app_id": 999, "feature_hash": "f" * 64},
                            ]
                        }
                    }
                ]
            }
        ]
    )
    assert await _cited_titles(db_session, run) == {"440": "Portal 2"}
    assert await _cited_titles(db_session, _run([{}])) == {}
