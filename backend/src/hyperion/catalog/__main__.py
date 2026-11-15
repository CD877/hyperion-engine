"""Catalog management CLI.

Usage:
    python -m hyperion.catalog seed [--limit N] [--delay S] [--max-pages N]
    python -m hyperion.catalog grow [--limit N] [--dry-run] [--min-reviews N] ...
    python -m hyperion.catalog refresh-index
    python -m hyperion.catalog enrich [--batch-size N]
    python -m hyperion.catalog embed [--batch-size N]
    python -m hyperion.catalog tag-details [--batch-size N] [--limit N]
    python -m hyperion.catalog enrich-minimal [--check] [--limit N]
    python -m hyperion.catalog canonical-ids [--batch-size N] [--limit N]
    python -m hyperion.catalog console-metadata [--dry-run] [--refresh]
        [--platform xbox|playstation] [--limit N]
    python -m hyperion.catalog playstation-catalog [--dry-run] [--refresh]
        [--part flags|native|all] [--min-ratings N] [--limit N]
    python -m hyperion.catalog assign-identities [--check]

All commands require POSTGRES_* env vars (or database_url in settings).
The `canonical-ids`, `console-metadata` and `playstation-catalog` commands additionally require
IGDB_CLIENT_ID and IGDB_CLIENT_SECRET (Twitch app credentials).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from dataclasses import asdict

from hyperion.config import get_settings
from hyperion.db import dispose_engine, get_sessionmaker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
# httpx logs every request URL at INFO, and a URL can carry a credential. The API and worker
# quiet it in `observability.logging`; an operator's captured output deserves the same.
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)


async def _run_seed(limit: int, delay: float, max_pages: int) -> None:
    from hyperion.catalog.seeder import seed_catalog

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        result = await seed_catalog(
            session,
            limit=limit,
            request_delay_s=delay,
            max_pages=max_pages,
        )
    await dispose_engine()
    log.info(
        "seed complete — pages=%d raw=%d upserted=%d elapsed=%.1fs",
        result.pages_fetched,
        result.total_raw,
        result.total_upserted,
        result.elapsed_s,
    )


async def _run_grow(args: argparse.Namespace) -> None:
    import httpx

    from hyperion.catalog.client import SteamSpyClient
    from hyperion.catalog.growth import (
        GrowthFloor,
        RedisSkipStore,
        grow_catalog,
        make_steamspy_tag_fetcher,
    )
    from hyperion.redis_client import close_redis, get_redis

    floor = GrowthFloor(
        min_reviews=args.min_reviews,
        min_positive_ratio=args.min_positive,
        min_tags=args.min_tags,
    )
    try:
        async with (
            SteamSpyClient(request_delay_s=args.page_delay) as spy,
            httpx.AsyncClient(
                timeout=httpx.Timeout(30.0), headers={"Accept": "application/json"}
            ) as http,
        ):
            result = await grow_catalog(
                get_sessionmaker(),
                spy.stream_pages(max_pages=args.max_pages),
                make_steamspy_tag_fetcher(http, delay_s=args.delay),
                RedisSkipStore(get_redis()),
                floor=floor,
                limit=args.limit,
                commit_every=args.commit_every,
                dry_run=args.dry_run,
            )
    finally:
        await dispose_engine()
        await close_redis()
    # Aggregate counts only.
    print(json.dumps(asdict(result), sort_keys=True))


async def _run_refresh_index() -> None:
    from hyperion.catalog.growth import refresh_catalog_index

    try:
        async with get_sessionmaker()() as session, session.begin():
            report = await refresh_catalog_index(session)
        print(json.dumps(report, sort_keys=True))
    finally:
        await dispose_engine()


async def _run_embed(batch_size: int) -> None:
    from hyperion.catalog.embedder import embed_catalog

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session, session.begin():
        result = await embed_catalog(session, batch_size=batch_size)
    await dispose_engine()
    log.info("embed complete — %s", result)


async def _run_tag_details(batch_size: int, limit: int | None) -> None:
    from hyperion.catalog.tag_details import fetch_tag_details

    sessionmaker = get_sessionmaker()
    result = await fetch_tag_details(sessionmaker, batch_size=batch_size, limit=limit)
    await dispose_engine()
    log.info(
        "tag-details complete — processed=%d updated=%d empty=%d elapsed=%.1fs",
        result.total_processed,
        result.total_updated,
        result.total_empty,
        result.elapsed_s,
    )


async def _run_enrich(batch_size: int) -> None:
    from hyperion.catalog.enrich import enrich_hltb

    sessionmaker = get_sessionmaker()
    result = await enrich_hltb(sessionmaker, batch_size=batch_size)
    await dispose_engine()
    log.info(
        "enrich complete — processed=%d enriched=%d not_found=%d elapsed=%.1fs",
        result.total_processed,
        result.total_enriched,
        result.total_not_found,
        result.elapsed_s,
    )


async def _run_enrich_minimal(check: bool, limit: int | None) -> None:
    from hyperion.catalog.enrich_minimal import enrich_minimal_owned, minimal_report
    from hyperion.ingestion.errors import ProviderUnavailable

    try:
        factory = get_sessionmaker()
        if check:
            async with factory() as session:
                report = await minimal_report(session)
        else:
            result = await enrich_minimal_owned(factory, limit=limit)
            report = {
                "eligible": result.eligible,
                "enriched": result.enriched,
                "missed": result.missed,
                "failed": result.failed,
            }
        # Aggregate counts only: no names, provider IDs or account identifiers.
        print(json.dumps(report, sort_keys=True))
    except ProviderUnavailable:
        log.error("enrich-minimal stopped: the shared provider budget (Redis) is unavailable")
        sys.exit(3)
    finally:
        await dispose_engine()


async def _run_canonical_ids(batch_size: int, limit: int | None) -> None:
    from hyperion.catalog.canonical_ids import backfill_canonical_ids
    from hyperion.catalog.igdb import IGDBClient

    settings = get_settings()
    client_id = settings.igdb_client_id.get_secret_value()
    client_secret = settings.igdb_client_secret.get_secret_value()
    if not client_id or not client_secret:
        log.error(
            "IGDB_CLIENT_ID and IGDB_CLIENT_SECRET are required for canonical-ids. "
            "Register a Twitch app at https://dev.twitch.tv/console/apps, then set "
            "both via `just edit-secrets`."
        )
        sys.exit(2)

    sessionmaker = get_sessionmaker()
    async with IGDBClient(client_id, client_secret) as igdb_client:
        result = await backfill_canonical_ids(
            sessionmaker, igdb_client, batch_size=batch_size, limit=limit
        )
    await dispose_engine()
    log.info(
        "canonical-ids complete — processed=%d matched=%d unmatched=%d elapsed=%.1fs",
        result.total_processed,
        result.total_matched,
        result.total_unmatched,
        result.elapsed_s,
    )


async def _run_console_metadata(args: argparse.Namespace) -> None:
    from hyperion.catalog.console_metadata import refresh_console_metadata
    from hyperion.catalog.igdb import IGDBClient

    settings = get_settings()
    client_id = settings.igdb_client_id.get_secret_value()
    client_secret = settings.igdb_client_secret.get_secret_value()
    if not client_id or not client_secret:
        log.error(
            "IGDB_CLIENT_ID and IGDB_CLIENT_SECRET are required for console-metadata. "
            "Register a Twitch app at https://dev.twitch.tv/console/apps and add both to "
            "the runtime environment file."
        )
        sys.exit(2)

    try:
        async with IGDBClient(client_id, client_secret) as igdb_client:
            result = await refresh_console_metadata(
                get_sessionmaker(),
                igdb_client,
                dry_run=args.dry_run,
                refresh=args.refresh,
                platform_family=args.platform,
                limit=args.limit,
            )
    finally:
        await dispose_engine()
    # One tab-separated line per title asked (family, provider name, resolution, basis,
    # IGDB name, IGDB URL, tags): public game metadata and provider title names only.
    for line in result.lines:
        print(line)
    print(json.dumps({k: v for k, v in asdict(result).items() if k != "lines"}, sort_keys=True))
    if any(line.startswith("ABORTED") for line in result.lines):
        sys.exit(1)


async def _run_playstation_catalog(args: argparse.Namespace) -> None:
    from hyperion.catalog.igdb import IGDBClient
    from hyperion.catalog.playstation_igdb import refresh_playstation_catalog

    settings = get_settings()
    client_id = settings.igdb_client_id.get_secret_value()
    client_secret = settings.igdb_client_secret.get_secret_value()
    if not client_id or not client_secret:
        log.error(
            "IGDB_CLIENT_ID and IGDB_CLIENT_SECRET are required for playstation-catalog. "
            "Register a Twitch app at https://dev.twitch.tv/console/apps and add both to "
            "the runtime environment file."
        )
        sys.exit(2)

    try:
        async with IGDBClient(client_id, client_secret) as igdb_client:
            result = await refresh_playstation_catalog(
                get_sessionmaker(),
                igdb_client,
                part=args.part,
                min_ratings=args.min_ratings,
                refresh=args.refresh,
                limit=args.limit,
                dry_run=args.dry_run,
            )
    finally:
        await dispose_engine()
    # Per resolution: the count and the first 25 public game names, then the JSON result.
    for label, part in (("native", result.native), ("flags", result.flags)):
        if part is None:
            continue
        print(f"[{label}] changed={part.changed}")
        for resolution in sorted(part.counts):
            print(f"  {resolution}: {part.counts[resolution]}")
            for name in part.examples.get(resolution, []):
                print(f"    - {name}")
    print(json.dumps(result.to_json(), sort_keys=True))


async def _run_playstation() -> None:
    from hyperion.catalog.playstation import publish_playstation_catalog

    try:
        async with get_sessionmaker().begin() as session:
            changed = await publish_playstation_catalog(session)
        log.info("PlayStation catalog publication complete — changed=%d", changed)
    finally:
        await dispose_engine()


async def _run_assign_identities(check: bool) -> None:
    from hyperion.catalog.identity_backfill import backfill_identities, identity_report

    try:
        factory = get_sessionmaker()
        if check:
            async with factory() as session:
                result = await identity_report(session)
        else:
            result = await backfill_identities(factory)
        # Aggregate counts only: no names, provider IDs or account identifiers.
        print(json.dumps(result, sort_keys=True))
    finally:
        await dispose_engine()


def _non_negative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or more")
    return number


def _build_parser() -> argparse.ArgumentParser:
    from hyperion.catalog.growth import GrowthFloor

    parser = argparse.ArgumentParser(prog="python -m hyperion.catalog")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser(
        "publish-playstation",
        help="Publish reviewed PlayStation catalog using verified local encoder",
    )
    identities_p = sub.add_parser(
        "assign-identities",
        help="Assign permanent Hyperion identities (idempotent; aggregate output only)",
    )
    identities_p.add_argument(
        "--check", action="store_true", help="Report coverage read-only without assigning"
    )
    minimal_p = sub.add_parser(
        "enrich-minimal",
        help="Fetch public Steam tags for owned games that only have a minimal catalog identity",
    )
    minimal_p.add_argument(
        "--check", action="store_true", help="Report counts read-only without any provider request"
    )
    minimal_p.add_argument(
        "--limit", type=int, default=None, help="Max rows to process this run (default: all)"
    )
    seed_p = sub.add_parser("seed", help="Seed catalog from SteamSpy")
    seed_p.add_argument(
        "--limit", type=int, default=20_000, help="Max games to store (default: 20000)"
    )
    seed_p.add_argument(
        "--delay", type=float, default=1.1, help="Seconds between SteamSpy requests (default: 1.1)"
    )
    seed_p.add_argument(
        "--max-pages", type=int, default=100, help="Max SteamSpy pages to fetch (default: 100)"
    )

    floor = GrowthFloor()
    grow_p = sub.add_parser(
        "grow",
        help="Add long-tail games from SteamSpy's full list, tags first (resumable, paced)",
    )
    grow_p.add_argument(
        "--limit",
        type=int,
        default=5_000,
        help="Max tag requests this run; ~1 per second (default: 5000, about 1.5 hours)",
    )
    grow_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch the listing and report how many apps would be added; write nothing",
    )
    grow_p.add_argument(
        "--min-reviews", type=int, default=floor.min_reviews, help="Review floor (default: 20)"
    )
    grow_p.add_argument(
        "--min-positive",
        type=float,
        default=floor.min_positive_ratio,
        help="Minimum positive-review ratio (default: 0.6)",
    )
    grow_p.add_argument(
        "--min-tags",
        type=int,
        default=floor.min_tags,
        help="Minimum distinct SteamSpy tags to store a game (default: 3)",
    )
    grow_p.add_argument(
        "--delay", type=float, default=1.1, help="Seconds between tag requests (default: 1.1)"
    )
    grow_p.add_argument(
        "--page-delay",
        type=float,
        default=2.0,
        help="Seconds between SteamSpy listing pages (default: 2.0)",
    )
    grow_p.add_argument(
        "--max-pages", type=int, default=100, help="Max SteamSpy listing pages (default: 100)"
    )
    grow_p.add_argument(
        "--commit-every",
        type=int,
        default=250,
        help="Games per transaction; each commit bumps the catalog version (default: 250)",
    )

    sub.add_parser(
        "refresh-index",
        help="ANALYZE the catalog and recompute tag IDF for the current version (aggregates)",
    )

    enrich_p = sub.add_parser("enrich", help="Enrich catalog with HLTB hours")
    enrich_p.add_argument(
        "--batch-size", type=int, default=200, help="Games per progress log (default: 200)"
    )

    embed_p = sub.add_parser("embed", help="Compute sentence-transformer embeddings for catalog")
    embed_p.add_argument(
        "--batch-size", type=int, default=256, help="Rows per embedding batch (default: 256)"
    )

    tag_p = sub.add_parser(
        "tag-details", help="Fetch per-game tags from SteamSpy ?request=appdetails"
    )
    tag_p.add_argument(
        "--batch-size", type=int, default=200, help="Games per progress log (default: 200)"
    )
    tag_p.add_argument(
        "--limit", type=int, default=None, help="Max rows to process this run (default: all)"
    )

    canon_p = sub.add_parser(
        "canonical-ids",
        help="Map catalog Steam app_ids onto IGDB canonical cross-platform game IDs",
    )
    canon_p.add_argument(
        "--batch-size",
        type=int,
        default=250,
        help="Steam app_ids submitted per IGDB request (default: 250, IGDB cap: 500)",
    )
    canon_p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max rows to process this run (default: all unmapped)",
    )

    console_p = sub.add_parser(
        "console-metadata",
        help="Resolve native Xbox/PlayStation titles through IGDB into cited catalog tags",
    )
    console_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Ask IGDB and print every line, but write nothing and bump no version",
    )
    console_p.add_argument(
        "--refresh",
        action="store_true",
        help="Ask again for every title, including already identified ones",
    )
    console_p.add_argument(
        "--platform",
        choices=("xbox", "playstation"),
        default=None,
        help="Only this platform family (default: both)",
    )
    console_p.add_argument(
        "--limit", type=int, default=None, help="Max titles to ask IGDB about this run"
    )

    ps_catalog_p = sub.add_parser(
        "playstation-catalog",
        help="Label Steam rows released on PS4/PS5 and publish IGDB-cited PlayStation-native rows",
    )
    ps_catalog_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Ask IGDB and print every count, but write nothing and bump no version",
    )
    ps_catalog_p.add_argument(
        "--refresh",
        action="store_true",
        help="Ask again for every Steam row, including ones checked in the last 30 days",
    )
    ps_catalog_p.add_argument(
        "--part",
        choices=("flags", "native", "all"),
        default="all",
        help="flags: Steam rows only; native: PlayStation-native rows only (default: both)",
    )
    ps_catalog_p.add_argument(
        "--min-ratings",
        type=_non_negative_int,
        default=10,
        help="IGDB total_rating_count floor for NEW native rows (default: 10)",
    )
    ps_catalog_p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max Steam rows to ask about and max new native rows to publish this run",
    )

    return parser


def main() -> None:
    # Validate settings eagerly so bad config fails before any I/O
    settings = get_settings()
    log.info("connecting to %s", settings.database_url.split("@")[-1])

    parser = _build_parser()
    args = parser.parse_args()
    if args.command == "publish-playstation":
        asyncio.run(_run_playstation())
    elif args.command == "assign-identities":
        asyncio.run(_run_assign_identities(check=args.check))
    elif args.command == "grow":
        asyncio.run(_run_grow(args))
    elif args.command == "refresh-index":
        asyncio.run(_run_refresh_index())
    elif args.command == "enrich-minimal":
        asyncio.run(_run_enrich_minimal(check=args.check, limit=args.limit))
    elif args.command == "seed":
        asyncio.run(_run_seed(limit=args.limit, delay=args.delay, max_pages=args.max_pages))
    elif args.command == "enrich":
        asyncio.run(_run_enrich(batch_size=args.batch_size))
    elif args.command == "embed":
        asyncio.run(_run_embed(batch_size=args.batch_size))
    elif args.command == "tag-details":
        asyncio.run(_run_tag_details(batch_size=args.batch_size, limit=args.limit))
    elif args.command == "canonical-ids":
        asyncio.run(_run_canonical_ids(batch_size=args.batch_size, limit=args.limit))
    elif args.command == "console-metadata":
        asyncio.run(_run_console_metadata(args))
    elif args.command == "playstation-catalog":
        asyncio.run(_run_playstation_catalog(args))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
