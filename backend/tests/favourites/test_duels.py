"""This or that: the shortlist, the pairs, the list order and the nominations (spec §7.9)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import combinations
from uuid import uuid4

import pytest
from sqlalchemy import select

from hyperion.evidence import EvidenceRef
from hyperion.favourites import service
from hyperion.favourites.contracts import TOP_FIVE, DeclaredFavourite
from hyperion.favourites.duels import (
    DuelAnswer,
    Nomination,
    favourite_order,
    nominations,
    pair_order,
    shortlist,
)
from hyperion.favourites.guess import Guess
from hyperion.favourites.service import answer_duel, declare, list_duels, list_favourites, shelves
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.favourite import UserFavouriteDuelRow

DAY = datetime(2026, 11, 1, tzinfo=UTC)


def fav(app_id: int, day: int = 0, *, prompt_keys: tuple[str, ...] = (TOP_FIVE,)):
    return DeclaredFavourite(app_id, prompt_keys, DAY + timedelta(days=day), f"Game {app_id}")


def pooled(app_id: int, hours: float | None = 10.0) -> Guess:
    return Guess(app_id, f"Game {app_id}", hours, ("hours",))


def pair_hash(steam_id: int, low: int, high: int) -> str:
    return sha256(f"{steam_id}:{low}:{high}".encode()).hexdigest()


def order(shortlisted, **kwargs):
    base = {"answered": set(), "blocked": set(), "edition_keys": {}}
    return pair_order(101, shortlisted, **{**base, **kwargs})


# --- Pure: the shortlist ------------------------------------------------------------------


def test_shortlist_caps():
    declared = [fav(n, n) for n in range(1, 13)]
    pool = [pooled(n) for n in range(100, 110)]
    # Eight games in all; with enough declared favourites they fill it.
    assert shortlist(declared, pool) == tuple(range(1, 9))
    # Few declared: the pool tops it up, five undeclared at most, in pool order.
    assert shortlist([fav(1, 1), fav(2, 2)], pool) == (1, 2, 100, 101, 102, 103, 104)
    assert shortlist([fav(1, 1), fav(2, 2)], pool, undeclared_cap=2) == (1, 2, 100, 101)
    assert shortlist([fav(1, 1), fav(2, 2)], pool, cap=4) == (1, 2, 100, 101)
    # A pool game that is already declared is not counted twice; no pool, no extras.
    assert shortlist([fav(1, 1), fav(2, 2)], [pooled(2), pooled(7)]) == (1, 2, 7)
    assert shortlist([fav(1, 1), fav(2, 2)], []) == (1, 2)
    assert shortlist([], []) == ()


def test_shortlist_takes_declared_in_the_order_they_were_declared():
    declared = [fav(9, 3), fav(4, 1), fav(6, 2), fav(5, 1)]
    assert shortlist(declared, []) == (4, 5, 6, 9)


# --- Pure: the pairs ----------------------------------------------------------------------


def test_pairs_stable_and_hashed():
    games = (3, 1, 2, 4)
    result = order(games)
    expected = sorted(combinations(sorted(games), 2), key=lambda p: pair_hash(101, *p))
    assert result == tuple(expected)
    assert all(low < high for low, high in result)
    # The shortlist's own order does not matter, and the same account always sees the same order.
    assert order((1, 2, 3, 4)) == result == order((4, 3, 2, 1))
    # Another account sees another order of the same pairs.
    other = pair_order(202, games, answered=set(), blocked=set(), edition_keys={})
    assert sorted(other) == sorted(result)
    assert other != result
    # A limit takes the front of the same order.
    assert order(games, limit=3) == result[:3]
    assert len(order(tuple(range(1, 10)))) == 12


def test_pairs_exclude_answered_not_for_me_passed_and_same_edition():
    games = (1, 2, 3, 4, 5)
    everything = set(order(games, limit=99))
    assert len(everything) == 10
    # An answered pair is never asked again, whichever way the answer went.
    assert set(order(games, answered={(1, 2)}, limit=99)) == everything - {(1, 2)}
    # A blocked game (Not for me or passed over) is in no pair.
    blocked = set(order(games, blocked={3}, limit=99))
    assert blocked == {p for p in everything if 3 not in p}
    # Two editions of one game are never a pair; other pairs with either are kept.
    keys = {1: "foo", 2: "foo", 3: "bar"}
    same = set(order(games, edition_keys=keys, limit=99))
    assert same == everything - {(1, 2)}
    assert (1, 3) in same and (2, 3) in same
    # A game with no key has no edition constraint, even next to another unkeyed game.
    assert set(order(games, edition_keys={}, limit=99)) == everything


# --- Pure: the list order -----------------------------------------------------------------


def won(low: int, high: int, winner: str) -> DuelAnswer:
    return DuelAnswer(low, high, winner)


def test_favourite_order_by_wins_then_losses_then_declared_at():
    declared = [fav(1, 1), fav(2, 2), fav(3, 3), fav(4, 4)]
    assert favourite_order(declared, []) == (1, 2, 3, 4)
    duels = [won(1, 2, "high"), won(2, 3, "low"), won(3, 4, "low")]
    # 2 beat 1 and 3; 3 beat 4; 1 and 4 won nothing and lost once each.
    assert favourite_order(declared, duels) == (2, 3, 1, 4)
    # Equal wins: fewer times passed over first. 1, 2 and 4 each beat one game; only 1 lost once
    # (to 2), so 1 drops behind 2 and 4, which declared order alone would not do.
    declared = [fav(1, 1), fav(2, 2), fav(3, 3), fav(4, 4)]
    duels = [won(1, 3, "low"), won(3, 4, "high"), won(1, 2, "high")]
    assert favourite_order(declared, duels) == (2, 4, 1, 3)
    # A tie on wins and losses falls back to declared_at, then to the app id.
    assert favourite_order([fav(7, 2), fav(3, 1)], []) == (3, 7)
    assert favourite_order([fav(7, 1), fav(3, 1)], []) == (3, 7)


def test_favourite_order_counts_games_beaten_or_beating_undeclared_games():
    declared = [fav(1, 1), fav(2, 2)]
    # 2 beat game 50, which is not a favourite; that still is a win for 2.
    assert favourite_order(declared, [won(2, 50, "low")]) == (2, 1)
    # 1 lost to game 60: one loss for 1, so 2 comes first.
    assert favourite_order(declared, [won(1, 60, "high")]) == (2, 1)


def test_neither_counts_for_nobody():
    declared = [fav(1, 1), fav(2, 2), fav(3, 3)]
    assert favourite_order(declared, [won(1, 2, "neither"), won(2, 3, "neither")]) == (1, 2, 3)
    # And a "neither" next to a real answer changes nothing about that answer.
    assert favourite_order(declared, [won(1, 2, "neither"), won(2, 3, "high")]) == (3, 1, 2)
    assert nominations([won(5, 6, "neither"), won(5, 7, "neither")], {1}, set()) == ()


# --- Pure: nominations --------------------------------------------------------------------


def test_nomination_needs_two_distinct_wins():
    # One win is not enough, and two wins over the same game are still one distinct game.
    assert nominations([won(5, 6, "low")], {1}, set()) == ()
    assert nominations([won(5, 6, "low"), won(5, 6, "low")], {1}, set()) == ()
    two = [won(5, 6, "low"), won(5, 7, "low")]
    assert nominations(two, {1}, set()) == (Nomination(5, (6, 7)),)
    # Either side of a pair can win.
    assert nominations([won(3, 9, "high"), won(4, 9, "high")], set(), set()) == (
        Nomination(9, (3, 4)),
    )
    # A declared game, or one the person passed over, is never nominated.
    assert nominations(two, {5}, set()) == ()
    assert nominations(two, {1}, {5}) == ()
    # More wins first, then the lower app id; the games beaten are listed ascending.
    many = [
        won(1, 8, "high"),
        won(2, 8, "high"),
        won(3, 8, "high"),
        won(4, 5, "high"),
        won(5, 6, "low"),
    ]
    assert nominations(many, set(), set()) == (Nomination(8, (1, 2, 3)), Nomination(5, (4, 6)))


# --- Storage: answers, the list order, nominations and shelves ----------------------------


@pytest.fixture
async def games(db_factory):
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=n, name=f"Game {n}") for n in range(1, 8))
        db.add(CatalogGame(app_id=20, name="Foo"))
        db.add(CatalogGame(app_id=21, name="Foo Deluxe Edition"))
        db.add(CatalogGame(app_id=90, name="Gone Game", metadata_status="withdrawn"))


@pytest.fixture
def run(db_factory, account_generations):
    """Run one service call in its own transaction as account 101."""

    async def call(fn, *args, **kwargs):
        async with db_factory() as db:
            result = await fn(
                db, 101, *args, expected_auth_generation=account_generations[101], **kwargs
            )
            await db.commit()
            return result

    return call


@pytest.fixture
def revision(db_factory):
    async def read() -> int:
        async with db_factory() as db:
            value = await db.scalar(
                select(UserDataVersion.state_revision).where(UserDataVersion.steam_id == 101)
            )
            return value or 0

    return read


async def stored(db_factory) -> list[tuple[int, int, str]]:
    async with db_factory() as db:
        rows = await db.execute(
            select(
                UserFavouriteDuelRow.low_app_id,
                UserFavouriteDuelRow.high_app_id,
                UserFavouriteDuelRow.choice,
            ).order_by(UserFavouriteDuelRow.low_app_id, UserFavouriteDuelRow.high_app_id)
        )
        return [tuple(row) for row in rows]


def trajectory(hours: dict[int, float]) -> tuple[EvidenceRef, ...]:
    return tuple(
        EvidenceRef(
            evidence_id=f"game_trajectory:{app_id}",
            kind="game_trajectory",
            source="steam",
            app_ids=(app_id,),
            observed_at=DAY,
            sample_size=1,
            coverage=None,
            strength="limited",
            detail={"app_id": app_id, "name": f"Game {app_id}", "hours_total": value},
        )
        for app_id, value in hours.items()
    )


@pytest.fixture
def history(monkeypatch):
    """Serve a stored profile's game_trajectory refs to the service."""

    def serve(hours: dict[int, float]) -> None:
        evidence = trajectory(hours)

        async def fake(session, steam_id, as_of, *, expected_auth_generation):
            return evidence

        monkeypatch.setattr(service, "get_latest_profile_evidence", fake)

    return serve


async def test_answer_upserts_and_a_later_answer_replaces(run, db_factory, games):
    first = await run(answer_duel, 1, 2, "low")
    assert first.changed and first.consequence is None
    assert await stored(db_factory) == [(1, 2, "low")]
    # The same answer again changes nothing; a different answer replaces it.
    assert not (await run(answer_duel, 1, 2, "low")).changed
    assert (await run(answer_duel, 1, 2, "neither")).changed
    assert await stored(db_factory) == [(1, 2, "neither")]
    assert (await run(answer_duel, 1, 2, "high")).changed
    assert await stored(db_factory) == [(1, 2, "high")]


async def test_answer_for_unknown_or_withdrawn_game_is_rejected(run, db_factory, games):
    with pytest.raises(service.UnknownCatalogGame):
        await run(answer_duel, 1, 999, "low")
    with pytest.raises(service.UnknownCatalogGame):
        await run(answer_duel, 1, 90, "low")
    assert await stored(db_factory) == []


async def test_list_favourites_follows_the_duel_order(run, games):
    for n in (1, 2, 3):
        await run(declare, TOP_FIVE, n)
    assert [e.app_id for e in await run(list_favourites)] == [1, 2, 3]
    await run(answer_duel, 1, 3, "high")
    await run(answer_duel, 2, 3, "high")
    # 3 beat 1 and 2; 1 and 2 each lost once, so the declared order breaks the tie.
    assert [e.app_id for e in await run(list_favourites)] == [3, 1, 2]
    await run(answer_duel, 1, 2, "high")
    assert [e.app_id for e in await run(list_favourites)] == [3, 2, 1]
    # Changing the answer moves the list back.
    await run(answer_duel, 1, 3, "neither")
    await run(answer_duel, 2, 3, "neither")
    await run(answer_duel, 1, 2, "neither")
    assert [e.app_id for e in await run(list_favourites)] == [1, 2, 3]


async def test_withdrawn_favourite_is_skipped_everywhere(run, db_factory, games, history):
    history({6: 100.0})
    for app_id in (1, 2, 3):
        await run(declare, TOP_FIVE, app_id)
    # 3 (a favourite) and 6 (a played game) each beat 1; 6 also beats 2 and so is nominated.
    for low, high in ((1, 3), (1, 6), (2, 6)):
        await run(answer_duel, low, high, "high")
    assert [n.app_id for n in (await run(list_duels)).nominations] == [6]
    assert [e.app_id for e in await run(list_favourites)] == [3, 2, 1]
    # Both games are withdrawn from the catalog after being answered.
    async with db_factory.begin() as db:
        for app_id in (3, 6):
            (await db.get(CatalogGame, app_id)).metadata_status = "withdrawn"
    # Their answers count for nothing, so the declared order stands (1's two losses are void).
    assert [e.app_id for e in await run(list_favourites)] == [1, 2]
    duels = await run(list_duels)
    assert all({3, 6}.isdisjoint((p.low, p.high)) for p in duels.pairs)
    assert duels.nominations == ()
    result = await run(shelves)
    assert all(s.app_id not in (3, 6) for d in result.dose for s in d.suggestions)


async def test_pairs_exclude_answered_not_for_me_and_passed_games_in_the_service(
    run, db_factory, games, history, account_generations
):
    from hyperion.models.user_game_state import UserGameStateRow

    history({4: 400.0, 5: 300.0})
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    await run(declare, TOP_FIVE, 3)
    fresh = await run(list_duels)
    pairs = {(p.low, p.high) for p in fresh.pairs}
    # Three favourites plus the two played games make ten pairs, all of which are offered.
    assert pairs == {tuple(sorted(c)) for c in combinations((1, 2, 3, 4, 5), 2)}
    assert {(p.low_name, p.high_name) for p in fresh.pairs} >= {("Game 1", "Game 2")}
    await run(answer_duel, 1, 2, "low")
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=4,
                enjoyment="not_for_me",
            )
        )
    await run(service.set_pass, 5)
    after = await run(list_duels)
    assert {(p.low, p.high) for p in after.pairs} == {(1, 3), (2, 3)}


async def test_two_editions_of_one_game_are_never_a_pair(run, games):
    await run(declare, TOP_FIVE, 20)
    await run(declare, TOP_FIVE, 21)
    await run(declare, TOP_FIVE, 1)
    pairs = {(p.low, p.high) for p in (await run(list_duels)).pairs}
    assert pairs == {(1, 20), (1, 21)}


async def test_no_pairs_with_fewer_than_two_eligible_games(run, games):
    assert (await run(list_duels)).pairs == ()
    await run(declare, TOP_FIVE, 1)
    assert (await run(list_duels)).pairs == ()


async def test_nominations_come_from_two_distinct_wins_and_lead_shelf_chips(run, games, history):
    history({4: 400.0, 5: 300.0, 6: 200.0})
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    # Game 6 is played, not declared: it beats 1 and 2.
    await run(answer_duel, 1, 6, "high")
    assert (await run(list_duels)).nominations == ()
    await run(answer_duel, 2, 6, "high")
    nominated = (await run(list_duels)).nominations
    assert [(n.app_id, n.name, [o.app_id for o in n.over]) for n in nominated] == [
        (6, "Game 6", [1, 2])
    ]
    assert [o.name for o in nominated[0].over] == ["Game 1", "Game 2"]
    chips = (await run(shelves)).dose[0].suggestions
    assert chips[0].app_id == 6 and chips[0].nominated and chips[0].name == "Game 6"
    # Once the game is declared (on a shelf) it is no longer nominated.
    await run(declare, "story", 6)
    assert (await run(list_duels)).nominations == ()


async def test_a_passed_or_not_for_me_game_is_never_nominated(
    run, db_factory, games, history, account_generations
):
    from hyperion.models.user_game_state import UserGameStateRow

    history({6: 200.0, 7: 100.0})
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    for winner in (6, 7):
        await run(answer_duel, 1, winner, "high")
        await run(answer_duel, 2, winner, "high")
    assert {n.app_id for n in (await run(list_duels)).nominations} == {6, 7}
    await run(service.set_pass, 6)
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=7,
                enjoyment="not_for_me",
            )
        )
    assert (await run(list_duels)).nominations == ()


async def test_shelf_suggestions_lead_with_nominations(run, games, history):
    history({3: 400.0, 4: 300.0, 5: 200.0, 6: 100.0})
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    await run(answer_duel, 1, 5, "high")
    await run(answer_duel, 2, 5, "high")
    for item in (await run(shelves)).dose:
        chips = item.suggestions
        assert chips[0].app_id == 5 and chips[0].nominated is True
        assert all(c.nominated is False for c in chips[1:])
        assert [c.app_id for c in chips].count(5) == 1


async def test_duel_never_bumps_revision_or_changes_trace(
    run, db_factory, games, revision, account_generations
):
    from hyperion.recommendation_runs import inputs
    from hyperion.recommender.contracts import RunContext, RunRequest
    from hyperion.recommender.run_adapter import generate_ranked_run

    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add_all(
            CatalogGame(app_id=n, name=f"Pick {n}", positive=90 + n, negative=10) for n in (30, 31)
        )
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    request = RunRequest(uuid4(), "playstyle", RunContext(), DAY, scope="either")
    await inputs.prepare_inputs(db_factory, 101, DAY, expected_auth_generation=generation)

    async def trace():
        async with db_factory() as db:
            captured = await inputs.load_inputs(
                db, 101, request, expected_auth_generation=generation
            )
            return await generate_ranked_run(db, 101, request, captured.ranking), captured

    before, captured_before = await trace()
    revision_before = await revision()
    assert revision_before == 2
    assert [e.app_id for e in await run(list_favourites)] == [1, 2]
    await run(answer_duel, 1, 2, "high")
    await run(answer_duel, 1, 30, "low")
    assert await revision() == revision_before
    after, captured_after = await trace()
    # retrieval_metadata carries wall-clock timings; everything else must be identical.
    assert replace(after, retrieval_metadata={}) == replace(before, retrieval_metadata={})
    assert (
        after.retrieval_metadata["effective_quotas"]
        == before.retrieval_metadata["effective_quotas"]
    )
    assert captured_after.ranking.favourites == captured_before.ranking.favourites
    assert captured_after.policy_version == captured_before.policy_version
    assert await stored(db_factory) == [(1, 2, "high"), (1, 30, "low")]
    # The duel changed the list order (2 won once and never lost; 1 won once and lost once)
    # and only that.
    assert [e.app_id for e in await run(list_favourites)] == [2, 1]


async def test_duels_are_owner_scoped(db_factory, account_generations, games):
    async with db_factory() as db:
        await answer_duel(db, 101, 1, 2, "low", expected_auth_generation=account_generations[101])
        await db.commit()
    async with db_factory() as db:
        await service.declare(
            db, 202, TOP_FIVE, 1, expected_auth_generation=account_generations[202]
        )
        await service.declare(
            db, 202, TOP_FIVE, 2, expected_auth_generation=account_generations[202]
        )
        result = await list_duels(db, 202, expected_auth_generation=account_generations[202])
    # Account 202's pair (1, 2) is still open: 101's answer is not theirs.
    assert [(p.low, p.high) for p in result.pairs] == [(1, 2)]
