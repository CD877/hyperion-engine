"""CLI entrypoint: uv run python -m hyperion.ingestion

Reads STEAM_ID and STEAM_API_KEY from Settings (sourced from .env).
Exits 0 on success, 1 on any error. Error messages are sanitized.
"""

import asyncio
import sys

from hyperion.config import get_settings
from hyperion.ingestion.errors import IngestionError, SteamApiError
from hyperion.ingestion.runner import ingest_once


def main() -> None:
    settings = get_settings()

    if not settings.steam_api_key.get_secret_value():
        print("error: STEAM_API_KEY is required (SR1)", file=sys.stderr)
        sys.exit(1)

    if settings.steam_id == 0:
        msg = "error: STEAM_ID is required and must be a valid 64-bit Steam ID (SR2)"
        print(msg, file=sys.stderr)
        sys.exit(1)

    try:
        report = asyncio.run(ingest_once(settings.steam_id))
        print(f"ingestion ok: {report}")
    except (SteamApiError, IngestionError) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
