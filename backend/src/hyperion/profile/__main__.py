"""Profile computation CLI.

Usage:
    python -m hyperion.profile compute
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger(__name__)


async def _run_compute(steam_id: int) -> None:
    from hyperion.db import dispose_engine, get_sessionmaker
    from hyperion.profile.builder import build_profile

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        profile = await build_profile(session, steam_id)
    await dispose_engine()

    output = {
        "steam_id": profile.steam_id,
        "computed_at": profile.computed_at.isoformat(),
        "completionist": profile.completionist,
        "avg_session_hours": round(profile.avg_session_hours, 2),
        "stickiness": profile.stickiness,
        "recency_drift": profile.recency_drift,
        "difficulty_seeker": profile.difficulty_seeker,
        "genre_fingerprint": dict(profile.genre_fingerprint),
        "session_profile": profile.session_profile,
        "taste_embedding_dims": len(profile.taste_embedding),
    }
    print(json.dumps(output, indent=2))


def main() -> None:
    import argparse

    from hyperion.config import get_settings

    parser = argparse.ArgumentParser(prog="python -m hyperion.profile")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("compute", help="Compute player profile and print JSON")
    args = parser.parse_args()

    settings = get_settings()
    if settings.steam_id is None:
        print("error: STEAM_ID must be set", file=sys.stderr)
        sys.exit(1)

    if args.command == "compute":
        asyncio.run(_run_compute(settings.steam_id))


if __name__ == "__main__":
    main()
