"""Read-only play-trajectory report for one account: the real-library read.

Builds the evidence profile exactly as the service would (no writes, no snapshot)
and prints every per-game trajectory ref, every franchise run and every
player-level observation. Names and app ids only; no vectors, no credentials.

Usage (from backend, with DATABASE_URL pointing at the account's database):
    python scripts/preview_trajectory.py --steam-id <id>
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Mapping
from datetime import UTC, datetime

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.builder import build_evidence_profile
from hyperion.profile.models import PlayerProfile


def _num(value: object, width: int, digits: int = 1) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return f"{'-':>{width}}"
    return f"{value:{width}.{digits}f}" if digits else f"{int(value):{width}d}"


def _ratio_text(detail: Mapping[str, object]) -> str:
    earned = detail.get("earned_by_source") or {}
    defined = detail.get("defined_by_source") or {}
    if not isinstance(earned, Mapping) or not isinstance(defined, Mapping):
        return "-"
    return " ".join(
        f"{src}:{earned.get(src, 0)}/{defined.get(src, 0)}"
        for src in sorted(set(earned) | set(defined))
    )


def trajectory_report(profile: PlayerProfile) -> str:
    games = [r for r in profile.evidence if r.kind == "game_trajectory"]
    observations = [r for r in profile.evidence if r.kind == "observation"]
    lines = [
        f"{'game':40s} {'sources':9s} {'archetype':23s} {'rule':15s} {'earned/defined':26s} "
        f"{'span_d':>6s} {'tail_d':>6s} {'hours':>7s} {'x_hltb':>6s} {'rho':>6s} "
        f"{'rare_e':>6s} {'sess':>5s} {'mean_m':>6s}"
    ]

    def hours(ref: object) -> float:
        detail = getattr(ref, "detail", {})
        value = detail.get("hours_total")
        return float(value) if isinstance(value, (int, float)) else -1.0

    for ref in sorted(games, key=hours, reverse=True):
        d = ref.detail
        lines.append(
            f"{str(d.get('name'))[:40]:40s} {','.join(d.get('sources') or ()):9s} "
            f"{str(d.get('archetype')):23s} {str(d.get('rule_id')):15s} {_ratio_text(d):26s} "
            f"{_num(d.get('unlock_span_days'), 6, 0)} {_num(d.get('tail_days'), 6, 0)} "
            f"{_num(d.get('hours_total'), 7)} {_num(d.get('hours_per_main'), 6)} "
            f"{_num(d.get('rarity_rank_corr'), 6, 2)} {_num(d.get('rare_early_share'), 6, 2)} "
            f"{_num(d.get('session_count'), 5, 0)} {_num(d.get('mean_session_minutes'), 6)}"
        )
    lines.append("")
    lines.append("franchise runs:")
    for ref in observations:
        if ref.evidence_id.startswith("franchise_run:"):
            lines.append(f"  {ref.detail.get('label')}  app_ids={list(ref.app_ids)}")
    lines.append("")
    lines.append("player-level observations:")
    for ref in observations:
        if ref.evidence_id.startswith(("unlock_", "franchise_run:")):
            continue
        d = ref.detail
        lines.append(
            f"  {ref.evidence_id:55s} {str(d.get('value')):>10s}  n={ref.sample_size:<5d} "
            f"{str(d.get('source_class'))}"
        )
    return "\n".join(lines)


async def main(steam_id: int) -> None:
    factory = get_sessionmaker()
    try:
        async with factory() as session:
            result = await build_evidence_profile(
                session,
                steam_id,
                as_of=datetime.now(UTC),
                declared_inputs=PreferencesOut(),
                expected_encoder_version=None,
                current_owned_app_ids=None,
            )
            await session.rollback()  # read-only by construction; make it explicit
        print(trajectory_report(result.profile))
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-id", type=int, required=True)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # game names are not cp1252
    asyncio.run(main(args.steam_id))
