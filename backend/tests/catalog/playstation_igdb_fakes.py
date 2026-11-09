"""Fixture IGDB records and a fake client for the PlayStation catalog command tests.

Nothing here reaches the network: the fake answers from dicts and records what was asked.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterable, Sequence

from hyperion.catalog.igdb import PLAYSTATION_WALK_FIELDS, IGDBGameRecord


def rec(
    game_id: int,
    name: str = "",
    *,
    platforms: Iterable[int] = (),
    game_type: int | None = 0,
    version_parent: int | None = None,
    parent_game: int | None = None,
    steam: Iterable[str] = (),
    alt: Iterable[str] = (),
    genres: Iterable[str] = (),
    themes: Iterable[str] = (),
    perspectives: Iterable[str] = (),
    modes: Iterable[str] = (),
    keywords: Iterable[str] = (),
    ratings: int | None = 100,
    cover: str | None = None,
    store_urls: Iterable[tuple[int | None, str]] = (),
    year: int | None = 2015,
) -> IGDBGameRecord:
    return IGDBGameRecord(
        game_id,
        name or f"Game {game_id}",
        f"https://www.igdb.com/games/game-{game_id}",
        tuple(alt),
        game_type,
        tuple(platforms),
        year,
        tuple(genres),
        tuple(themes),
        tuple(perspectives),
        tuple(modes),
        tuple(keywords),
        tuple(steam),
        version_parent,
        ratings,
        cover,
        tuple(store_urls),
        parent_game,
    )


class FakeIGDB:
    """Answers the PlaystationIGDB protocol from canned data and records every call.

    ``claims`` maps a Steam app id to the games claiming it; ``games`` maps an IGDB id to its
    record (parents, withdrawal re-reads); ``walk`` is every accepted PS4/PS5 game, filtered by
    the rating floor the way IGDB's ``total_rating_count >= N`` would, and by nothing else.
    """

    def __init__(
        self,
        *,
        claims: dict[int, Sequence[IGDBGameRecord]] | None = None,
        games: Iterable[IGDBGameRecord] = (),
        walk: Iterable[IGDBGameRecord] = (),
        on_lookup: Callable[[int], None] | None = None,
    ) -> None:
        self.claims = {app: tuple(records) for app, records in (claims or {}).items()}
        self.games = {record.game_id: record for record in games}
        self.walk = list(walk)
        self.on_lookup = on_lookup
        self.lookups: list[list[int]] = []
        self.id_lookups: list[list[int]] = []
        self.walks: list[tuple[int | None, str]] = []

    async def lookup_steam_games(
        self, app_ids: Sequence[int]
    ) -> dict[int, tuple[IGDBGameRecord, ...]]:
        self.lookups.append(list(app_ids))
        if self.on_lookup is not None:
            self.on_lookup(len(self.lookups))
        return {app: self.claims[app] for app in app_ids if app in self.claims}

    async def games_by_ids(
        self, ids: Sequence[int], *, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> dict[int, IGDBGameRecord]:
        self.id_lookups.append(list(ids))
        return {i: self.games[i] for i in ids if i in self.games}

    async def walk_playstation_games(
        self, *, min_ratings: int | None, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> AsyncIterator[IGDBGameRecord]:
        self.walks.append((min_ratings, fields))
        for record in sorted(self.walk, key=lambda r: r.game_id):
            if min_ratings is not None and (record.total_rating_count or 0) < min_ratings:
                continue
            yield record
