"""Read-only completion-unlock report for one account: the real-library read.

Lists every platform record the completion rule accepts (the achievement or trophy whose
own text says the game was finished, the platinum, or a complete unlock set), which
catalog game it reaches through the existing history joins, and which native titles it
cannot reach. No writes, no vectors, no credentials.

Usage (from backend, with DATABASE_URL pointing at the account's database):
    python scripts/preview_completions.py --steam-id <id>
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select

from hyperion.auth.models import User
from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.profile.completion import (
    PlatformCompletions,
    completions_by_app,
    load_platform_completions,
)
from hyperion.profile.connected import ConnectedProjection, load_connected_projection


def completion_report(
    platforms: PlatformCompletions,
    projection: ConnectedProjection,
    names: dict[int, str],
    owned: frozenset[int],
) -> str:
    mapped = completions_by_app(
        projection.history,
        projection.trophies,
        steam=platforms.steam,
        playstation=platforms.playstation,
        xbox=platforms.xbox,
    )
    lines = [
        f"Steam unlock text: {platforms.steam_text_rows} of {platforms.steam_unlocked_rows} "
        "achieved rows carry a name/description "
        "(0 means no achievement sync has run since migration 0021).",
        "",
        f"catalog games with a completion record: {len(mapped)}",
        f"{'app_id':>9s}  {'library':7s}  {'game':42s}  record",
    ]
    for app_id, signals in sorted(mapped.items(), key=lambda kv: names.get(kv[0], "").casefold()):
        library = "steam" if app_id in owned else "history"
        for index, signal in enumerate(signals):
            head = (
                f"{app_id:>9d}  {library:7s}  {names.get(app_id, '?')[:42]:42s}"
                if index == 0
                else " " * 63
            )
            lines.append(f"{head}  {signal.sentence()}")
    reached = {s for signals in mapped.values() for s in signals}
    unreached = [
        (platforms.playstation_titles.get(key, key), signal)
        for key, signal in platforms.playstation.items()
        if signal not in reached
    ] + [
        (platforms.xbox_titles.get(key, key), signal)
        for key, signal in platforms.xbox.items()
        if signal not in reached
    ]
    lines.append("")
    lines.append(f"native titles with a completion record but no catalog join: {len(unreached)}")
    for title, signal in sorted(unreached, key=lambda pair: pair[0].casefold()):
        lines.append(f"  {title[:42]:42s}  {signal.sentence()}")
    return "\n".join(lines)


async def main(steam_id: int) -> int:
    factory = get_sessionmaker()
    try:
        async with factory() as session:
            generation = await session.scalar(
                select(User.auth_generation).where(User.steam_id == steam_id)
            )
            if generation is None:
                print(f"no account {steam_id}", file=sys.stderr)
                return 1
            projection = await load_connected_projection(session, steam_id, generation)
            platforms = await load_platform_completions(session, steam_id, generation)
            app_ids = set(platforms.steam) | {g.app_id for g in projection.history.games}
            names = {
                app: name
                for app, name in (
                    await session.execute(
                        select(CatalogGame.app_id, CatalogGame.name).where(
                            CatalogGame.app_id.in_(app_ids)
                        )
                    )
                ).all()
            }
            owned = frozenset(
                (
                    await session.scalars(
                        select(OwnedGame.app_id).where(OwnedGame.steam_id == steam_id)
                    )
                ).all()
            )
        print(completion_report(platforms, projection, names, owned))
        return 0
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-id", type=int, required=True)
    sys.exit(asyncio.run(main(parser.parse_args().steam_id)))
