"""Read-only tally of the Quick check card for one account.

Reports how many games the card would ask about (flagged by the current profile, ignoring
answers and the current report's picks), how many have a saved answer, the answer mix and
the share of answers saying the question was wrong about the game (played elsewhere,
finished, not a game). Descriptive only: there is no promotion gate, and nothing here reads
back into ranking. Reads the current profile snapshot; it never builds one.

Usage (from backend, with DATABASE_URL pointing at the account's database):
    python scripts/quick_check_tally.py --steam-id <id>
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from hyperion.auth.models import User
from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.decision.quick_check import (
    ANSWER_LABELS,
    Flagged,
    classify_answer,
    load_flagged,
    tally,
)
from hyperion.preferences.contracts import UserGameState
from hyperion.preferences.service import list_game_states
from hyperion.profile.service import get_latest_profile_evidence


def tally_report(flagged: list[Flagged], states: dict[int, UserGameState], now: datetime) -> str:
    counts = tally([f.app_id for f in flagged], states)
    rate, share = counts["response_rate"], counts["false_positive_share"]
    answers = counts["answers"]
    assert isinstance(answers, dict)
    lines = [
        f"flagged: {counts['flagged']}",
        f"answered: {counts['answered']}  unanswered: {counts['unanswered']}",
        f"response rate: {'n/a' if rate is None else f'{rate:.0%}'}",
        "answer mix: "
        + ", ".join(f"{label} {answers[label]}" for label in (*ANSWER_LABELS, "other")),
        f"false-positive share of answers: {'n/a' if share is None else f'{share:.0%}'}",
        "",
        f"{'app_id':>9s}  {'hours':>6s}  {'idle days':>9s}  {'game':40s}  answer",
    ]
    for f in sorted(flagged, key=lambda f: f.name.casefold()):
        state = states.get(f.app_id)
        label = "-" if state is None else classify_answer(state)
        lines.append(
            f"{f.app_id:>9d}  {f.hours:>6.1f}  {(now - f.last_played).days:>9d}  "
            f"{f.name[:40]:40s}  {label}"
        )
    return "\n".join(lines)


async def main(steam_id: int) -> int:
    factory = get_sessionmaker()
    now = datetime.now(UTC)
    try:
        async with factory() as session:
            generation = await session.scalar(
                select(User.auth_generation).where(User.steam_id == steam_id)
            )
            if generation is None:
                print(f"no account {steam_id}", file=sys.stderr)
                return 1
            if (
                await get_latest_profile_evidence(
                    session, steam_id, now, expected_auth_generation=generation
                )
                is None
            ):
                print(
                    "no profile built for the current inputs; open the app to build one",
                    file=sys.stderr,
                )
                return 2
            flagged = await load_flagged(
                session,
                steam_id,
                frozenset(),
                now,
                expected_auth_generation=generation,
                limit=10_000,
                include_answered=True,
            )
            states = await list_game_states(session, steam_id, expected_auth_generation=generation)
        print(tally_report(flagged, states, now))
        return 0
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-id", type=int, required=True)
    sys.exit(asyncio.run(main(parser.parse_args().steam_id)))
