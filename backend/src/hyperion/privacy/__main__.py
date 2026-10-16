"""Explicit operator lifecycle commands; never initializes during application startup."""

import argparse
import asyncio

from hyperion.privacy.journal import get_journal


async def _reconcile() -> None:
    from hyperion.db import dispose_engine, get_sessionmaker
    from hyperion.privacy.service import reconcile_erasure
    from hyperion.redis_client import close_redis, get_redis

    try:
        count = await reconcile_erasure(get_sessionmaker(), get_redis())
        print(f"reconciled_accounts={count}")
    finally:
        await dispose_engine()
        await close_redis()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["initialize", "check", "repair", "reconcile"])
    parser.add_argument("--quarantined", action="store_true")
    parser.add_argument("--empty-backup-set-confirmed", action="store_true")
    args = parser.parse_args()
    if args.operation == "initialize":
        if not args.quarantined or not args.empty_backup_set_confirmed:
            parser.error("initialization requires quarantine and a confirmed empty backup set")
        get_journal().initialize()
    elif args.operation == "check":
        get_journal().check()
    elif args.operation == "repair":
        if not args.quarantined:
            parser.error("repair requires stopped API/worker and verified latest recovery copy")
        get_journal().repair()
    else:
        if not args.quarantined:
            parser.error("operator reconciliation requires quarantined API/worker")
        asyncio.run(_reconcile())


if __name__ == "__main__":
    main()
