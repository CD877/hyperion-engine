"""Replay ranking for one account against a DISPOSABLE database copy and print the picks.

Generates runs in memory with the real input loader and generator; nothing is saved
except a fresh profile snapshot when the current one is stale (--rebuild). Refuses to
run unless DATABASE_URL points at a disposable `hyperion_test_<12 hex>` database.

    uv run python scripts/replay_ranking.py --steam-id 7656... [--rebuild] [--refresh]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from hyperion.auth.models import User
from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.models.catalog_game import CatalogGame
from hyperion.recommendation_runs.inputs import load_inputs, prepare_inputs
from hyperion.recommendation_runs.service import ProfilePreparationRequired
from hyperion.recommender.contracts import RunContext, RunRequest
from hyperion.recommender.run_adapter import generate_ranked_run

DISPOSABLE = re.compile(r"/hyperion_test_[0-9a-f]{12}(\?|$)")


def _guard() -> None:
    url = os.environ.get("DATABASE_URL", "")
    if not DISPOSABLE.search(url):
        sys.exit("refusing: DATABASE_URL must point at a disposable hyperion_test_<hex> database")
    # A restored throwaway copy has no erasure journal. The erased-account check guards
    # live data only, so it is stubbed here and nowhere else; the URL guard above still
    # confines this tool to a disposable database.
    import hyperion.data_versions as data_versions
    import hyperion.privacy.journal as journal

    async def _no_journal(_generation: object) -> None:
        return None

    journal.check_generation = _no_journal  # type: ignore[assignment]
    data_versions.check_generation = _no_journal  # type: ignore[attr-defined]


async def _names(factory, app_ids: set[int]) -> dict[int, str]:
    async with factory() as session:
        rows = await session.execute(
            select(CatalogGame.app_id, CatalogGame.name).where(CatalogGame.app_id.in_(app_ids))
        )
        return {app: name for app, name in rows}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--steam-id", type=int, required=True)
    parser.add_argument("--modes", default="similar,playstyle,mood")
    parser.add_argument("--scopes", default="discovery,library")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--rebuild", action="store_true", help="build a fresh profile first")
    parser.add_argument("--refresh", action="store_true", help="also replay a forced refresh")
    args = parser.parse_args()
    _guard()
    factory = get_sessionmaker()
    async with factory() as session:
        user = (
            await session.execute(select(User).where(User.steam_id == args.steam_id))
        ).scalar_one()
    generation = user.auth_generation
    now = datetime.now(UTC)
    if args.rebuild:
        await prepare_inputs(factory, args.steam_id, now, expected_auth_generation=generation)
    for mode in args.modes.split(","):
        for scope in args.scopes.split(","):
            request = RunRequest(uuid4(), mode, RunContext(), now, scope=scope)  # type: ignore[arg-type]
            async with factory() as session:
                try:
                    captured = await load_inputs(
                        session, args.steam_id, request, expected_auth_generation=generation
                    )
                except ProfilePreparationRequired:
                    sys.exit("profile snapshot is stale for this code: rerun with --rebuild")
                inputs = replace(captured.ranking, previous_suggested_app_ids=frozenset())
                runs = [
                    ("first", await generate_ranked_run(session, args.steam_id, request, inputs))
                ]
                if args.refresh:
                    # Mirrors production: a forced request gets a new request ID (and so a
                    # new sampling seed) and the previous run's shown items as the
                    # previously-suggested set (inputs.load_inputs reads its impressions).
                    again = replace(request, request_id=uuid4(), force_refresh=True)
                    shown = frozenset(i.app_id for i in runs[0][1].items)
                    refreshed = replace(inputs, previous_suggested_app_ids=shown)
                    runs.append(
                        (
                            "refresh",
                            await generate_ranked_run(session, args.steam_id, again, refreshed),
                        )
                    )
            for label, run in runs:
                items = run.items[: args.top]
                names = await _names(factory, {i.app_id for i in items})
                traces = {t.app_id: t for t in run.candidate_snapshot}
                print(f"\n== {mode} / {scope} / {label}  ({len(run.items)} items)")
                for item in items:
                    f = traces[item.app_id].features
                    print(
                        f"{item.rank:>3} {names.get(item.app_id, item.app_id)!s:<48.48} "
                        f"{item.pool:<8} cos={f.get('anchor_cosine') or 0:.3f} "
                        f"ovl={f.get('overlap', 0):.3f} rel={f.get('relevance', 0):.3f} "
                        f"fit={f.get('mode_fit', 1):.2f} "
                        f"div={f.get('diversity_penalty', 0):.3f}"
                    )
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
