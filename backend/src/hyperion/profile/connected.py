"""Conservative account-scoped play history; catalog IDs do not prove Steam ownership."""

import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from math import log1p
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.models import User
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.profile.contracts import ProfileSourceContribution

GAME_CATEGORIES = frozenset({"ps4_game", "ps5_native_game", "pspc_game"})


def title_key(name: str) -> str:
    # Preserve non-Latin letters: unrelated names must never match an empty key.
    value = unicodedata.normalize("NFKD", name.replace("™", "").replace("®", "")).casefold()
    return "".join(c for c in value if c.isalnum())


# Explicit edition equivalents, versioned with BUILDER_VERSION. No fuzzy/sequel
# or remake matching. Target names must exist uniquely in the current catalog.
_ALIASES = {
    title_key(source): target
    for source, target in (
        ("Horizon Zero Dawn", "Horizon Zero Dawn Complete Edition"),
        ("The Witcher 3: Wild Hunt — Remastered", "The Witcher 3: Wild Hunt"),
        ("THE KING OF FIGHTERS XIV", "THE KING OF FIGHTERS XIV STEAM EDITION"),
        ("Nioh", "Nioh: Complete Edition"),
        ("FINAL FANTASY VII REMAKE", "FINAL FANTASY VII REMAKE INTERGRADE"),
        ("Devil May Cry 5 Series", "Devil May Cry 5"),
        ("Shadow of the Tomb Raider", "Shadow of the Tomb Raider: Definitive Edition"),
        ("Ghost of Tsushima", "Ghost of Tsushima DIRECTOR'S CUT"),
        ("Sekiro: Shadows Die Twice", "Sekiro: Shadows Die Twice - GOTY Edition"),
        ("Dying Light 2", "Dying Light 2 Stay Human: Reloaded Edition"),
        ("Like a Dragon: Infinite Wealth PS4 & PS5", "Like a Dragon: Infinite Wealth"),
        ("KINGDOM HEARTS III", "KINGDOM HEARTS III + Re Mind (DLC)"),
        ("DEATH STRANDING", "DEATH STRANDING DIRECTOR'S CUT"),
    )
}


def _time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(UTC) if stamp.utcoffset() is not None else None
    except ValueError:
        return None


@dataclass(frozen=True)
class ConnectedGame:
    app_id: int
    playtime_minutes: float
    last_played_at: datetime | None
    observed_at: datetime
    source_keys: tuple[str, ...]

    def recent_weight(self, as_of: datetime) -> float:
        if (
            self.last_played_at is None
            or not timedelta(0) <= as_of - self.last_played_at <= timedelta(days=14)
            or not timedelta(0) <= as_of - self.observed_at <= timedelta(hours=24)
        ):
            return 0.0
        # Last-played support, never claimed recent minutes.
        return log1p(max(1, self.playtime_minutes))


@dataclass(frozen=True)
class ConnectedHistory:
    games: tuple[ConnectedGame, ...] = ()
    game_records: int = 0
    matched_records: int = 0
    excluded_records: int = 0

    @property
    def app_ids(self) -> frozenset[int]:
        return frozenset(g.app_id for g in self.games)


def project_history(
    rows: Sequence[PsnEvidence], catalog: Sequence[tuple[int, str]]
) -> ConnectedHistory:
    index: dict[str, set[int]] = defaultdict(set)
    for app, catalog_name in catalog:
        key = title_key(catalog_name)
        if key:
            index[key].add(app)
    groups: dict[int, list[PsnEvidence]] = defaultdict(list)
    eligible = 0
    for row in rows:
        if row.kind != "game" or row.data.get("category") not in GAME_CATEGORIES:
            continue
        eligible += 1
        name = row.data.get("name")
        if not isinstance(name, str):
            continue
        key = title_key(name)
        # The PS4 original shares its name with a separate PS5/PC rebuild.
        # https://www.playstation.com/en-us/games/until-dawn/
        if row.data.get("category") == "ps4_game" and key == title_key("Until Dawn"):
            continue
        hits = index.get(key, set())
        if not hits and key in _ALIASES:
            hits = index.get(title_key(_ALIASES[key]), set())
        if len(hits) == 1:
            groups[next(iter(hits))].append(row)
    games = []
    for app, members in sorted(groups.items()):
        seconds = [r.data.get("playtime_seconds") for r in members]
        # Regional/PS4/PS5/PC histories can overlap; max is a conservative bound.
        minutes = max((s for s in seconds if type(s) is int and s >= 0), default=0) / 60
        dates = [t for r in members if (t := _time(r.data.get("lastPlayedDateTime"))) is not None]
        games.append(
            ConnectedGame(
                app,
                minutes,
                max(dates, default=None),
                max(r.observed_at for r in members),
                tuple(sorted(r.source_key for r in members)),
            )
        )
    return ConnectedHistory(
        tuple(games), eligible, sum(map(len, groups.values())), len(rows) - eligible
    )


async def load_connected_history(
    session: AsyncSession, steam_id: int, generation: UUID | None = None
) -> ConnectedHistory:
    if generation is None:
        generation = await session.scalar(
            select(User.auth_generation).where(User.steam_id == steam_id)
        )
    if generation is None:
        return ConnectedHistory()
    rows = (
        await session.scalars(
            select(PsnEvidence)
            .join(PsnConnection, PsnConnection.id == PsnEvidence.connection_id)
            .where(
                PsnEvidence.steam_id == steam_id,
                PsnEvidence.auth_generation == generation,
                PsnConnection.steam_id == steam_id,
                PsnConnection.auth_generation == generation,
                PsnEvidence.kind == "game",
            )
        )
    ).all()
    if not rows:
        return ConnectedHistory()
    # Two public columns only, never vectors or credentials. No provider I/O.
    catalog = (await session.execute(select(CatalogGame.app_id, CatalogGame.name))).all()
    return project_history(rows, [(app, name) for app, name in catalog])


def current_recent_sources(
    sources: Sequence[ProfileSourceContribution],
    steam_games: Sequence[OwnedGame],
    connected: ConnectedHistory,
    as_of: datetime,
) -> tuple[ProfileSourceContribution, ...]:
    """Refresh each feed's recency without changing durable observed snapshots."""
    weights = {game.app_id: game.recent_weight(as_of) for game in connected.games}
    for game in steam_games:
        if game.updated_at and timedelta(0) <= as_of - game.updated_at <= timedelta(hours=24):
            weights[game.app_id] = max(
                weights.get(game.app_id, 0), log1p(max(0, game.playtime_2weeks or 0))
            )
    return tuple(replace(source, recent_weight=weights.get(source.app_id, 0)) for source in sources)
