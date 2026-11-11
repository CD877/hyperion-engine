"""The guess pool (spec §7.5): pure, no SQL, deterministic."""

from datetime import UTC, datetime

from hyperion.evidence import EvidenceRef
from hyperion.favourites.guess import guess_pool
from hyperion.preferences.contracts import UserGameState


def ref(app_id: int, name: str, hours: float | None = None, **detail: object) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=f"game_trajectory:{app_id}",
        kind="game_trajectory",
        source="steam",
        app_ids=(app_id,),
        observed_at=datetime(2026, 11, 1, tzinfo=UTC),
        sample_size=1,
        coverage=None,
        strength="limited",
        detail={"app_id": app_id, "name": name, "hours_total": hours, **detail},
    )


def eligible(*refs: EvidenceRef) -> dict[int, tuple[str, dict[str, object]]]:
    return {r.detail["app_id"]: (r.detail["name"], {}) for r in refs}  # type: ignore[misc]


def ids(pool) -> list[int]:
    return [g.app_id for g in pool]


def test_pool_round_robin_e_h_c():
    # a is only enjoyed, b and c only have hours, d only a cited completion record.
    refs = [
        ref(1, "Alpha"),
        ref(2, "Bravo", 50.0),
        ref(3, "Charlie", 20.0),
        ref(4, "Delta", has_completion_record=True),
    ]
    states = {1: UserGameState(app_id=1, enjoyment="enjoyed")}
    pool = guess_pool(refs, states, eligible=eligible(*refs), exclude=frozenset())
    assert ids(pool) == [1, 2, 4, 3]


def test_pool_skips():
    refs = [
        ref(1, "Keeper", 10.0),
        ref(2, "Not Mine", 90.0),
        ref(3, "Excluded", 90.0),
        ref(4, "Uncertain", 90.0, uncertain_join=True),
        ref(5, "Some Game Demo", 90.0),
        ref(6, "Excluded By Caller", 90.0),
        ref(7, "Absent From Catalog", 90.0),
        ref(8, "Elsewhere", 5.0),
    ]
    states = {
        2: UserGameState(app_id=2, enjoyment="not_for_me"),
        3: UserGameState(app_id=3, excluded=True),
        8: UserGameState(app_id=8, status="played_elsewhere"),
    }
    catalog = eligible(*refs)
    del catalog[7]
    pool = guess_pool(refs, states, eligible=catalog, exclude=frozenset({6}))
    assert ids(pool) == [1, 8]


def test_pool_one_per_edition_base():
    refs = [
        ref(5, "Stellar Quest", 12.0),
        ref(6, "Stellar Quest Definitive Edition", 80.0),
        ref(7, "Orbit Quest", 30.0),
        ref(8, "Orbit Quest Remastered", 30.0),
    ]
    pool = guess_pool(refs, {}, eligible=eligible(*refs), exclude=frozenset())
    # More hours wins; equal hours falls to the lower app id.
    assert sorted(ids(pool)) == [6, 7]


def test_basis_order_and_sources():
    refs = [
        ref(1, "Everything", 120.0, has_completion_record=True),
        ref(2, "Reported Finished", 3.0),
    ]
    states = {
        1: UserGameState(app_id=1, enjoyment="enjoyed"),
        2: UserGameState(app_id=2, status="completed"),
    }
    pool = {g.app_id: g for g in guess_pool(refs, states, eligible=eligible(*refs), exclude=set())}
    assert pool[1].basis == ("enjoyed", "completion_record", "hours")
    assert pool[2].basis == ("reported_completed", "hours")
    assert "completion_record" not in pool[2].basis


def test_unknown_hours_sort_last():
    refs = [
        ref(1, "Zero Known", None),
        ref(2, "Small", 1.0),
        ref(3, "Large", 200.0),
        ref(4, "Also Unknown", None),
    ]
    states = {
        1: UserGameState(app_id=1, enjoyment="enjoyed"),
        2: UserGameState(app_id=2, enjoyment="enjoyed"),
        3: UserGameState(app_id=3, enjoyment="enjoyed"),
        4: UserGameState(app_id=4, enjoyment="enjoyed"),
    }
    pool = guess_pool(refs, states, eligible=eligible(*refs), exclude=frozenset())
    assert ids(pool) == [3, 2, 1, 4]
    assert [g.hours_total for g in pool] == [200.0, 1.0, None, None]


def test_pool_is_deterministic():
    refs = [ref(n, f"Game {n}", float(n % 7)) for n in range(1, 40)]
    states = {n: UserGameState(app_id=n, enjoyment="enjoyed") for n in range(1, 40, 5)}
    first = guess_pool(refs, states, eligible=eligible(*refs), exclude=frozenset())
    second = guess_pool(list(reversed(refs)), states, eligible=eligible(*refs), exclude=set())
    assert first == second and len(first) > 5
