"""Trusted local preview using canonical saved runs and SQL successful-refresh quota.

Supply the intended account incarnation explicitly. The command never discovers
and substitutes a newer incarnation. Existing runs retain their original facts.
"""

from __future__ import annotations

import argparse
import asyncio
import textwrap
from uuid import UUID, uuid4

from hyperion.auth.session import CurrentUser
from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.decision.schemas import DecisionItem
from hyperion.decision.service import build_decision_report
from hyperion.recommendation_runs.application import save_run
from hyperion.recommendation_runs.schemas import RunCreate
from hyperion.recommender.contracts import Mode, Scope


def _fmt_section(label: str, items: list[DecisionItem]) -> str:
    out = [f"\n## {label}" if items else f"\n## {label}  (empty)\n"]
    for item in items:
        out.extend(
            [
                f"  #{item.rank:>2}  {item.verdict.value:<20} {item.confidence.value:<6} "
                f"score={item.score:.3f}  app_id={item.app_id}",
                f"      {item.name}",
                f"      WHY  {item.why_this_fits}",
            ]
        )
        if item.evidence_tags:
            out.append(f"      FACTS {', '.join(item.evidence_tags)}")
    return "\n".join(out)


async def main(
    steam_id: int,
    auth_generation: UUID,
    *,
    mode: Mode = "playstyle",
    scope: Scope = "library",
    limit_per_section: int = 3,
    run_id: UUID | None = None,
    request_id: UUID | None = None,
    force_refresh: bool = False,
) -> None:
    factory = get_sessionmaker()
    try:
        if run_id is None:
            _, envelope = await save_run(
                factory,
                CurrentUser(steam_id, "trusted-local", auth_generation),
                RunCreate(
                    request_id=request_id or uuid4(),
                    mode=mode,
                    scope=scope,
                    force_refresh=force_refresh,
                ),
            )
            run_id = envelope.run.run_id
        async with factory() as session:
            sections, items, notes, source_mode = await build_decision_report(
                session,
                steam_id,
                mode,
                limit_per_section,
                expected_auth_generation=auth_generation,
                run_id=run_id,
                scope=scope,
            )
        print(f"\n=== Decision Report (mode={source_mode}, scope={scope}, run={run_id}) ===")
        print(f"Total items returned: {len(items)}")
        for note in notes:
            print(textwrap.fill(note, width=100))
        for section in sections:
            print(_fmt_section(section.label, section.items))
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-id", type=int, required=True)
    parser.add_argument("--account-incarnation", type=UUID, required=True)
    parser.add_argument("--run-id", type=UUID)
    parser.add_argument("--request-id", type=UUID)
    parser.add_argument("--mode", choices=("similar", "playstyle", "mood"), default="playstyle")
    parser.add_argument("--scope", choices=("library", "discovery", "either"), default="library")
    parser.add_argument("--limit", type=int, choices=range(1, 21), default=3)
    parser.add_argument("--force-refresh", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.steam_id < 2**63:
        parser.error("--steam-id must be a positive signed 64-bit integer")
    if args.run_id and (args.request_id or args.force_refresh):
        parser.error("--run-id reads issued history; creation options require a new run")
    asyncio.run(
        main(
            args.steam_id,
            args.account_incarnation,
            mode=args.mode,
            scope=args.scope,
            limit_per_section=args.limit,
            run_id=args.run_id,
            request_id=args.request_id,
            force_refresh=args.force_refresh,
        )
    )
