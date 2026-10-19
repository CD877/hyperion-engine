"""End-to-end native history support without a fabricated catalog identity."""

from dataclasses import replace
from datetime import timedelta

from pydantic import TypeAdapter

from hyperion.profile.models import PlayerProfile
from tests.profile.test_connected import NOW, row
from tests.recommender.test_channels import IDENTITY, V1, Repository, feature, inputs, request


def native_profile():
    from hyperion.profile.connected import project_history

    history = project_history([row("bb", "Bloodborne", playtime_seconds=7200)], [])
    assert len(getattr(history, "native_games", ())) == 1
    from hyperion.profile.external import enrich_external_sources

    return replace(
        PlayerProfile(101, NOW),
        external_sources=enrich_external_sources(
            history.native_games, as_of=NOW, expected_encoder_version=None
        ),
    )


def test_native_profile_roundtrip_and_old_snapshot_defaults():
    profile = native_profile()
    adapter = TypeAdapter(PlayerProfile)
    assert adapter.validate_json(adapter.dump_json(profile)) == profile
    old = adapter.validate_python({"steam_id": 101, "computed_at": NOW.isoformat()})
    assert old.external_sources == ()


async def test_console_only_tags_retrieve_rank_and_render_real_source_name():
    from hyperion.profile.affinity import project_affinity
    from hyperion.profile.evidence import profile_evidence_out
    from hyperion.recommender.run_adapter import generate_ranked_run_from_repository

    profile = native_profile()
    data = inputs(membership=frozenset())
    data = replace(data, profile_snapshot=replace(data.profile_snapshot, profile=profile))
    repo = Repository([feature(10, ("Racing",)), feature(20, ("Action RPG", "Souls-like"))])
    generated = await generate_ranked_run_from_repository(
        repo, 101, request(mode="playstyle"), data, expected_encoder_version=None
    )
    assert generated.lead_app_id == 20
    chosen = generated.items[0]
    assert "Bloodborne" in chosen.shown_reason
    assert "Steam app" not in chosen.shown_reason
    assert chosen.explanation["observed_title_count"] == 1
    assert chosen.explanation["facts"][0]["app_ids"] == ()
    assert chosen.explanation["facts"][0]["detail"]["source_titles"] == ("Bloodborne",)
    assert (
        chosen.explanation["facts"][0]["detail"]["external_sources"][0]["platform"] == "playstation"
    )
    assert any(q.kind == "attributes" and "Action RPG" in q.tags for q in repo.queries)
    assert {f.app_id for f in repo.saved} <= {10, 20}
    affinity = project_affinity(
        (),
        {},
        external_sources=profile.external_sources,
        game_states={},
        preferences=data.preferences,
        expected_encoder_version=None,
    )
    out = profile_evidence_out(profile, "v1", affinity=affinity)
    interest = next(i for i in out["interests"] if i["facet"] == "Action RPG")
    assert interest["supporting_title_count"] == 1
    assert interest["title_examples"] == ["Bloodborne"]
    assert affinity.taste_embedding == ()


def test_native_semantic_provenance_and_recency_are_checked_independently():
    from hyperion.catalog.feature_contracts import make_encoder_input
    from hyperion.profile.affinity import project_affinity
    from hyperion.profile.external import current_external_sources

    profile = native_profile()
    source = profile.external_sources[0]
    encoded = make_encoder_input(source.name, source.tags)
    verified = replace(
        source,
        embedding=V1,
        canonical_input_hash=encoded.input_hash,
        embedding_input_hash=encoded.input_hash,
        embedding_encoder_version=IDENTITY,
    )
    data = inputs()

    def affinity(sources):
        return project_affinity(
            (),
            {},
            external_sources=sources,
            game_states={},
            preferences=data.preferences,
            expected_encoder_version=IDENTITY,
        )

    assert affinity((verified,)).taste_embedding == V1
    assert affinity((replace(verified, embedding_input_hash="wrong"),)).taste_embedding == ()
    expired = current_external_sources(
        (verified,), profile.external_sources, NOW + timedelta(hours=25)
    )
    assert affinity(expired).taste_embedding == V1
    assert affinity(expired).recent_taste_embedding == ()
    assert current_external_sources((verified,), (), NOW) == ()
