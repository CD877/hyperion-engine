"""Headless preview of the decision report against the live DB.

Bypasses HTTP + Steam OpenID auth — calls `build_decision_report` directly.
Same logic the route uses; just no session / CSRF / quota. For solo
validation when you want to see what the page WOULD render before
clicking through.
"""

from __future__ import annotations

import asyncio
import textwrap

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.decision.service import build_decision_report

STEAM_ID = 76561198000001001


def _fmt_section(label: str, items: list) -> str:
    if not items:
        return f"\n## {label}  (empty)\n"
    out = [f"\n## {label}"]
    for i in items:
        out.append(
            f"  #{i.rank:>2}  {i.verdict.value:<20} {i.confidence.value:<6} "
            f"score={i.score:.3f}  app_id={i.app_id}"
        )
        out.append(f"      {i.name}")
        out.append(f"      WHY  {i.why_this_fits}")
        if i.risk:
            out.append(f"      RISK {i.risk}")
        if i.best_time_to_play:
            out.append(f"      WHEN {i.best_time_to_play}")
        if i.evidence_tags:
            out.append(f"      TAGS {', '.join(i.evidence_tags)}")
        if i.igdb_game_id:
            out.append(f"      IGDB {i.igdb_game_id}")
        out.append("")
    return "\n".join(out)


async def main(mode: str = "playstyle", limit_per_section: int = 3) -> None:
    sm = get_sessionmaker()
    async with sm() as session:
        sections, items, notes, source_mode = await build_decision_report(
            session=session,
            steam_id=STEAM_ID,
            mode=mode,
            limit_per_section=limit_per_section,
        )
    await dispose_engine()

    print(f"\n=== Decision Report (mode={source_mode}) ===")
    print(f"Total items returned: {len(items)}")
    print(f"Sections: {len(sections)} ({sum(1 for s in sections if s.items)} non-empty)")
    if notes:
        print("\nNotes:")
        for n in notes:
            print(f"  - {textwrap.fill(n, width=100, subsequent_indent='    ')}")

    for s in sections:
        print(_fmt_section(s.label, s.items))


if __name__ == "__main__":
    import sys

    mode = sys.argv[1] if len(sys.argv) > 1 else "playstyle"
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    asyncio.run(main(mode, limit))
