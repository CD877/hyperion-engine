"""CLI entrypoint: uv run python -m hyperion.ingestion [subcommand]

Subcommands:
  ingest      Fetch owned games + playtime (default)
  achievements  Fetch achievement data for top-N games

Reads STEAM_ID and STEAM_API_KEY from Settings (sourced from .env).
Exits 0 on success, 1 on any error. Error messages are sanitized.
"""

import argparse
import asyncio
import sys

from hyperion.config import get_settings
from hyperion.ingestion.errors import IngestionError, SteamApiError
from hyperion.ingestion.runner import AchievementReport, ingest_achievements, ingest_once


def _check_settings() -> int:
    settings = get_settings()
    if not settings.steam_api_key.get_secret_value():
        print("error: STEAM_API_KEY is required (SR1)", file=sys.stderr)
        sys.exit(1)
    if settings.steam_id is None:
        print(
            "error: STEAM_ID is required and must be a valid 64-bit Steam ID (SR2)",
            file=sys.stderr,
        )
        sys.exit(1)
    return settings.steam_id


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m hyperion.ingestion")
    parser.add_argument("--steam-id", type=int, default=None)
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("ingest", help="Fetch owned games + playtime")
    ach_parser = sub.add_parser("achievements", help="Fetch achievement data for top-N games")
    ach_parser.add_argument(
        "--top-n",
        type=int,
        default=50,
        help="Deprecated compatibility option; each durable slice attempts at most50 due apps",
    )
    args = parser.parse_args()

    steam_id = args.steam_id if args.steam_id is not None else _check_settings()
    if not 1 <= steam_id < 2**63:
        parser.error("--steam-id must be a positive 64-bit Steam ID")

    try:
        if args.cmd == "achievements":
            report: AchievementReport = asyncio.run(ingest_achievements(steam_id, top_n=args.top_n))
            print(f"achievements ok: {report}")
        else:
            result = asyncio.run(ingest_once(steam_id))
            print(f"ingestion ok: {result}")
    except (SteamApiError, IngestionError) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
