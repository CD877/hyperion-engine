"""Adapters from provider evidence rows to play-trajectory inputs.

Pure functions over captured rows, plus account-fenced SQL loaders at the
bottom. Nothing here invents a session, a duration or a difficulty: Steam gives
unlock timestamps and global rates; PlayStation gives trophy text, earn rates,
earned timestamps and per-game play counts and durations; Xbox gives achievement
text and unlock timestamps; Steam sync deltas give minutes played between two syncs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.models import User
from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.models.recommendation_event import ActivityObservation
from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.profile.connected import ConnectedProjection
from hyperion.profile.mode_labels import label_mode
from hyperion.profile.trajectory import (
    DefinedAchievement,
    GameFacts,
    GameKey,
    MeasuredPlay,
    UnlockEvent,
)
from hyperion.profile.xbox_history import XBOX_KEY_PREFIX, is_xbox_key

# A playtime delta counts as a play window only when the previous sync of the same
# app is this close; a first sync after a long gap is one big delta, not a window.
_WINDOW_MAX_GAP = timedelta(hours=48)


def _time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp.astimezone(UTC) if stamp.utcoffset() is not None else None


def _rate(value: object) -> float | None:
    try:
        rate = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return rate if 0 <= rate <= 100 else None


def steam_unlock_events(
    achievements: Sequence[PlayerUnlock], percentages: Sequence[GameAchievementPct]
) -> tuple[tuple[UnlockEvent, ...], tuple[DefinedAchievement, ...]]:
    """Steam rows keyed `app:<id>`; no text, no labels, global rate when matched."""
    rates = {(p.app_id, p.api_name): p.percent for p in percentages if 0 <= p.percent <= 100}
    events: list[UnlockEvent] = []
    defined: list[DefinedAchievement] = []
    seen: set[tuple[str, str]] = set()
    for row in sorted(achievements, key=lambda a: (a.source_game_key, a.api_name)):
        if row.source != "steam" or not row.source_game_key.isdecimal():
            continue
        if (row.source_game_key, row.api_name) in seen:
            continue
        seen.add((row.source_game_key, row.api_name))
        app_id = int(row.source_game_key)
        key = f"app:{app_id}"
        rate = rates.get((app_id, row.api_name))
        defined.append(
            DefinedAchievement(
                "steam", key, rate, earned_undated=bool(row.achieved) and row.unlock_time is None
            )
        )
        if row.achieved and row.unlock_time is not None:
            events.append(
                UnlockEvent("steam", key, row.unlock_time, rate, None, None, (), row.api_name)
            )
    return tuple(events), tuple(defined)


def trophy_game_keys(projection: ConnectedProjection) -> Mapping[str, GameKey]:
    """Trophy-set source key -> game key, via represented game records or trophy-only games."""
    by_source_key: dict[str, GameKey] = {}
    for game in projection.history.games:
        for source_key in game.source_keys:
            by_source_key[source_key] = f"app:{game.app_id}"
    for native in projection.history.native_games:
        for source_key in native.source_keys:
            by_source_key[source_key] = native.source_id
    keys: dict[str, GameKey] = {}
    for title_key, members in projection.trophies.represented.items():
        for source_key, _exact in members:
            if source_key in by_source_key:
                keys[title_key] = by_source_key[source_key]
                break
    for row in projection.title_rows:
        supplemental = "trophy-title:" + row.source_key
        if row.source_key not in keys and supplemental in by_source_key:
            keys[row.source_key] = by_source_key[supplemental]
    return keys


def psn_unlock_events(
    rows: Sequence[PsnEvidence], game_keys: Mapping[str, GameKey]
) -> tuple[
    tuple[UnlockEvent, ...],
    tuple[DefinedAchievement, ...],
    Mapping[GameKey, Mapping[str, int]],
    int,
]:
    """Earned trophies as labelled events; every trophy as a defined entry; unmapped count."""
    definitions = {r.source_key: r.data for r in rows if r.kind == "definition"}
    events: list[UnlockEvent] = []
    defined: list[DefinedAchievement] = []
    labels_by_game: dict[GameKey, Counter[str]] = {}
    unmapped = 0
    for row in sorted((r for r in rows if r.kind == "earning"), key=lambda r: r.source_key):
        data = row.data
        title_key = data.get("title_key")
        if not isinstance(title_key, str):
            title_key = row.source_key.rsplit(":", 1)[0]
        earned = data.get("earned") is True
        key = game_keys.get(title_key)
        if key is None:
            unmapped += earned
            continue
        rate = _rate(data.get("trophyEarnedRate"))
        defined.append(DefinedAchievement("psn", key, rate))
        definition = definitions.get(row.source_key)
        labels: tuple[str, ...] = ()
        name = detail = None
        if definition is not None:
            name = definition.get("trophyName")
            detail = definition.get("trophyDetail")
            name = name if isinstance(name, str) else None
            detail = detail if isinstance(detail, str) else None
            labels = label_mode(name, detail, hidden=bool(definition.get("trophyHidden")))
            labels_by_game.setdefault(key, Counter()).update(labels)
        if not earned:
            continue
        at = _time(data.get("earnedDateTime"))
        if at is None:
            continue
        text = ": ".join(part for part in (name, detail) if part) or None
        tier = data.get("trophyType")
        events.append(
            UnlockEvent(
                "psn",
                key,
                at,
                rate,
                tier if isinstance(tier, str) else None,
                text,
                labels,
                row.source_key,
            )
        )
    return (
        tuple(events),
        tuple(defined),
        {key: dict(counter) for key, counter in labels_by_game.items()},
        unmapped,
    )


def xbox_game_keys(projection: ConnectedProjection) -> Mapping[str, GameKey]:
    """Xbox title ID -> game key, for titles the history joined or kept as native."""
    keys: dict[str, GameKey] = {}
    for game in projection.history.games:
        for source_key in game.source_keys:
            if is_xbox_key(source_key):
                keys[source_key.removeprefix(XBOX_KEY_PREFIX)] = f"app:{game.app_id}"
    for native in projection.history.native_games:
        for source_key in native.source_keys:
            if is_xbox_key(source_key):
                keys[source_key.removeprefix(XBOX_KEY_PREFIX)] = native.source_id
    return keys


def xbox_unlock_events(
    rows: Sequence[XboxEvidence], game_keys: Mapping[str, GameKey]
) -> tuple[tuple[UnlockEvent, ...], tuple[DefinedAchievement, ...]]:
    """Unlocked achievements as events; every achievement as a defined entry.

    One person's identities may hold the same title, so an achievement counts once:
    unlocked if any identity unlocked it, dated by the earliest unlock.
    """
    by_entry: dict[tuple[str, str], list[XboxEvidence]] = {}
    for row in rows:
        title_id = row.data.get("title_id") or row.source_key.partition(":")[0]
        by_entry.setdefault((title_id, row.source_key), []).append(row)
    events: list[UnlockEvent] = []
    defined: list[DefinedAchievement] = []
    for (title_id, source_key), members in sorted(by_entry.items()):
        key = game_keys.get(title_id)
        if key is None:
            continue
        unlocked = [m for m in members if m.data.get("unlocked") is True]
        times = [t for m in unlocked if (t := _time(m.data.get("time_unlocked"))) is not None]
        rate = _rate(members[0].data.get("rarity"))
        defined.append(
            DefinedAchievement("xbox", key, rate, earned_undated=bool(unlocked) and not times)
        )
        if times:
            detail = members[0].data
            text = ": ".join(
                part
                for part in (detail.get("name"), detail.get("description"))
                if isinstance(part, str) and part
            )
            events.append(
                UnlockEvent("xbox", key, min(times), rate, None, text or None, (), source_key)
            )
    return tuple(events), tuple(defined)


def _measured(key: GameKey, members: Sequence[Mapping[str, object]]) -> MeasuredPlay | None:
    seconds = [s for m in members if type(s := m.get("playtime_seconds")) is int and s >= 0]
    counts = [c for m in members if type(c := m.get("playCount")) is int and c >= 0]
    firsts = [t for m in members if (t := _time(m.get("firstPlayedDateTime"))) is not None]
    lasts = [t for m in members if (t := _time(m.get("lastPlayedDateTime"))) is not None]
    if not (seconds or counts or firsts or lasts):
        return None
    # Regional and PS4/PS5 records overlap; max is the conservative bound for both.
    return MeasuredPlay(
        "psn",
        key,
        max(seconds) // 60 if seconds else None,
        max(counts) if counts else None,
        min(firsts) if firsts else None,
        max(lasts) if lasts else None,
        (),
    )


def psn_measured_play(projection: ConnectedProjection) -> tuple[MeasuredPlay, ...]:
    """Provider-reported duration, play count and first/last played per connected game."""
    rows = {r.source_key: r.data for r in projection.game_rows}
    out: list[MeasuredPlay] = []
    for game in projection.history.games:
        members = [rows[k] for k in game.source_keys if k in rows]
        measured = _measured(f"app:{game.app_id}", members)
        if measured is not None:
            out.append(measured)
    for native in projection.history.native_games:
        members = [rows[k] for k in native.source_keys if k in rows]
        measured = _measured(native.source_id, members)
        if measured is not None:
            out.append(measured)
    return tuple(out)


def steam_play_windows(
    rows: Sequence[ActivityObservation],
) -> tuple[tuple[tuple[datetime, datetime, int], ...], int | None]:
    """Minutes between two syncs of one app, when the syncs are close; plus history span."""
    ordered = sorted(rows, key=lambda r: (r.app_id, r.observed_at))
    windows: list[tuple[datetime, datetime, int]] = []
    for previous, current in zip(ordered, ordered[1:], strict=False):
        if previous.app_id != current.app_id:
            continue
        if previous.kind != "playtime_increased" or current.kind != "playtime_increased":
            continue
        if current.observed_at - previous.observed_at > _WINDOW_MAX_GAP:
            continue
        if current.after_value > current.before_value:
            windows.append(
                (
                    previous.observed_at,
                    current.observed_at,
                    current.after_value - current.before_value,
                )
            )
    stamps = [r.observed_at for r in rows]
    days = (max(stamps) - min(stamps)).days if len(stamps) >= 2 else None
    return tuple(windows), days


def connected_game_facts(
    projection: ConnectedProjection,
    measured: Sequence[MeasuredPlay],
    features: Mapping[int, CatalogFeatureData],
) -> tuple[GameFacts, ...]:
    """Facts for connected games: catalog-matched ones keyed `app:<id>`, native by source_id."""
    by_key = {m.game_key: m for m in measured}
    out: list[GameFacts] = []
    for game in projection.history.games:
        key = f"app:{game.app_id}"
        feature = features.get(game.app_id)
        play = by_key.get(key)
        last = [t for t in (game.last_played_at, play.last_played if play else None) if t]
        hours: dict[str, float] = {}
        if any(not is_xbox_key(k) for k in game.source_keys):
            hours["psn"] = (game.playtime_minutes - game.xbox_minutes) / 60
        if any(is_xbox_key(k) for k in game.source_keys):
            hours["xbox"] = game.xbox_minutes / 60
        out.append(
            GameFacts(
                key,
                game.app_id,
                feature.name if feature else str(game.app_id),
                tuple(feature.facets) if feature else (),
                feature.hltb_main_hours if feature else None,
                hours,
                max(last) if last else None,
                play.first_played if play else None,
            )
        )
    for native in projection.history.native_games:
        play = by_key.get(native.source_id)
        out.append(
            GameFacts(
                native.source_id,
                None,
                native.name,
                native.facets,
                None,
                {"xbox" if native.platform == "xbox" else "psn": native.playtime_minutes / 60},
                native.last_played_at,
                play.first_played if play else None,
            )
        )
    return tuple(out)


@dataclass(frozen=True)
class TrajectoryInputs:
    """Connected-platform inputs the builder merges with its own Steam rows."""

    connected_facts: tuple[GameFacts, ...] = ()
    connected_events: tuple[UnlockEvent, ...] = ()
    connected_defined: tuple[DefinedAchievement, ...] = ()
    connected_measured: tuple[MeasuredPlay, ...] = ()
    defined_labels: Mapping[GameKey, Mapping[str, int]] = ()  # type: ignore[assignment]
    unmapped_trophy_events: int = 0
    activity_rows: tuple[ActivityObservation, ...] = ()
    observed_at: datetime | None = None
    completion_app_ids: frozenset[int] = frozenset()
    uncertain_app_ids: frozenset[int] = frozenset()

    def __post_init__(self) -> None:
        for name in ("connected_facts", "connected_events", "connected_defined"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        object.__setattr__(self, "connected_measured", tuple(self.connected_measured))
        object.__setattr__(self, "activity_rows", tuple(self.activity_rows))
        object.__setattr__(
            self, "defined_labels", {k: dict(v) for k, v in dict(self.defined_labels).items()}
        )


async def resolve_generation(session: AsyncSession, steam_id: int) -> UUID | None:
    value = await session.scalar(select(User.auth_generation).where(User.steam_id == steam_id))
    return value if isinstance(value, UUID) else None


async def load_trophy_rows(
    session: AsyncSession, steam_id: int, generation: UUID
) -> tuple[PsnEvidence, ...]:
    """Earning and definition rows fenced to the current connection and account generation."""
    rows = await session.scalars(
        select(PsnEvidence)
        .join(PsnConnection, PsnConnection.id == PsnEvidence.connection_id)
        .where(
            PsnEvidence.steam_id == steam_id,
            PsnEvidence.auth_generation == generation,
            PsnConnection.steam_id == steam_id,
            PsnConnection.auth_generation == generation,
            PsnEvidence.kind.in_(("earning", "definition")),
        )
        .order_by(PsnEvidence.source_key, PsnEvidence.kind)
    )
    return tuple(rows.all())


async def load_xbox_achievement_rows(
    session: AsyncSession, steam_id: int, generation: UUID
) -> tuple[XboxEvidence, ...]:
    """Every achievement, locked or not, fenced to the current connections and generation."""
    rows = await session.scalars(
        select(XboxEvidence)
        .join(XboxConnection, XboxConnection.id == XboxEvidence.connection_id)
        .where(
            XboxEvidence.steam_id == steam_id,
            XboxEvidence.auth_generation == generation,
            XboxConnection.steam_id == steam_id,
            XboxConnection.auth_generation == generation,
            XboxEvidence.kind == "achievement",
        )
        .order_by(XboxEvidence.source_key)
    )
    return tuple(rows.all())


async def load_activity_rows(
    session: AsyncSession, steam_id: int, generation: UUID
) -> tuple[ActivityObservation, ...]:
    rows = await session.scalars(
        select(ActivityObservation)
        .where(
            ActivityObservation.steam_id == steam_id,
            ActivityObservation.auth_generation == generation,
            ActivityObservation.kind == "playtime_increased",
        )
        .order_by(ActivityObservation.app_id, ActivityObservation.observed_at)
    )
    return tuple(rows.all())
