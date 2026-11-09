"""Conservative account-scoped play history; catalog IDs do not prove Steam ownership."""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from math import log1p
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.models import User
from hyperion.decision.facets import extract_facets
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.profile.console_metadata import (
    ConsoleMetadataMap,
    identified_record,
    load_console_metadata,
    steam_join,
)
from hyperion.profile.contracts import ProfileSourceContribution
from hyperion.profile.external import ExternalGameSource, has_recent_observation
from hyperion.profile.playstation_metadata import (
    is_known_playstation_game,
    lookup_playstation_metadata,
)
from hyperion.profile.playstation_trophies import TrophyTitleClassification, classify_trophy_titles

GAME_CATEGORIES = frozenset({"ps4_game", "ps5_native_game", "pspc_game"})
_TITLE_PLATFORMS = {"CUSA": "PS4", "PPSA": "PS5"}


def _listed_platforms(row: PsnEvidence) -> set[str]:
    """Every platform a trophy set lists, including PC and Vita (identity evidence)."""
    platform = row.data.get("trophyTitlePlatform")
    return (
        {p.strip().upper() for p in platform.split(",") if p.strip()}
        if isinstance(platform, str)
        else set()
    )


def psn_platform_ok(
    category: object, trophy_only: bool, listed: set[str], row_platforms: frozenset[str]
) -> bool:
    """Whether a PSN title's own platform evidence fits a catalog row's platform labels.

    The registry's subset rule, not an intersection: a ``ps4_game`` or ``ps5_native_game``
    category must be among the row's platforms; a trophy set joins only when everything it
    lists is among them (a PS3+PS4 set does not join a PS4-only row). Anything else (PC,
    unknown, no category) proves no platform."""
    if trophy_only:
        return bool(listed) and listed <= row_platforms
    if category == "ps4_game":
        return "PS4" in row_platforms
    if category == "ps5_native_game":
        return "PS5" in row_platforms
    return False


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


def edition_alias_keys() -> frozenset[str]:
    """Title keys the PlayStation projection joins through an explicit edition alias."""
    return frozenset(_ALIASES)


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
    play_observations: tuple[tuple[datetime, datetime], ...] = ()
    # The part of playtime_minutes reported by Xbox; the rest is PlayStation's.
    xbox_minutes: float = 0.0

    def recent_weight(self, as_of: datetime) -> float:
        observations = self.play_observations or (
            ((self.observed_at, self.last_played_at),) if self.last_played_at is not None else ()
        )
        if not has_recent_observation(observations, as_of):
            return 0.0
        # Last-played support, never claimed recent minutes.
        return log1p(max(1, self.playtime_minutes))


@dataclass(frozen=True)
class RowDecision:
    """Why one game row joined, stayed native or was excluded (identity provenance).

    Recording a decision never changes the projection. joined bases: reviewed_release
    (reviewed entry plus one positive platform), reviewed_game, platform_conflict
    (taste joins, but Sony's title ID contradicts the reviewed platforms), edition_alias
    and exact_title. Candidates name the catalog rows a record could be but is not
    proven to be: a reviewed entry it cannot prove, or same-named catalog rows.

    IGDB-driven bases (PlayStation catalog expansion, ``catalog_igdb_platforms``): igdb_release
    (a cited IGDB game's native catalog row plus one positive platform), igdb_game (the same
    without one positive platform) and igdb_steam_release (the Steam release the record
    cites). A native row whose platforms do not fit, or two native rows for one game, stay
    uncertain: platform_conflict and ambiguous_igdb.
    """

    source_key: str
    outcome: str
    basis: str
    app_id: int | None = None
    platform: str | None = None
    candidates: tuple[int, ...] = ()


@dataclass(frozen=True)
class ConnectedHistory:
    games: tuple[ConnectedGame, ...] = ()
    game_records: int = 0
    matched_records: int = 0
    excluded_records: int = 0
    native_games: tuple[ExternalGameSource, ...] = ()
    media_records: int = 0
    trophy_only_games: int = 0
    uncertain_app_ids: frozenset[int] = frozenset()
    # How Xbox titles reached the profile (set by merge_history, which folds the Xbox
    # projection away): joined by exact name, joined through a cited IGDB Steam release,
    # native with cited IGDB tags, native without tags.
    xbox_matched_by_name: int = 0
    xbox_matched_by_igdb: int = 0
    xbox_tagged_native: int = 0
    xbox_untagged_native: int = 0

    @property
    def source_keys(self) -> frozenset[str]:
        return frozenset(key for game in self.games for key in game.source_keys) | frozenset(
            key for game in self.native_games for key in game.source_keys
        )

    @property
    def app_ids(self) -> frozenset[int]:
        return frozenset(g.app_id for g in self.games)

    @property
    def xbox_app_ids(self) -> frozenset[int]:
        return frozenset(
            g.app_id for g in self.games if any(k.startswith("xbox:") for k in g.source_keys)
        )

    @property
    def playstation_app_ids(self) -> frozenset[int]:
        return frozenset(
            g.app_id for g in self.games if any(not k.startswith("xbox:") for k in g.source_keys)
        )


def project_history(
    rows: Sequence[PsnEvidence],
    catalog: Sequence[tuple[int, str]],
    *,
    playstation_ids: Mapping[str, int] | None = None,
    decisions: list[RowDecision] | None = None,
    console_metadata: ConsoleMetadataMap | None = None,
    native_igdb: Mapping[int, tuple[int, ...]] | None = None,
    catalog_platforms: Mapping[int, frozenset[str]] | None = None,
) -> ConnectedHistory:
    """``native_igdb`` maps an IGDB game id to the non-withdrawn native catalog rows carrying
    it; ``catalog_platforms`` maps a catalog app id to its platform labels."""
    from hyperion.catalog.playstation_registry import lookup_playstation_catalog

    def decide(row: PsnEvidence, outcome: str, basis: str, **detail: object) -> None:
        if decisions is not None:
            decisions.append(RowDecision(row.source_key, outcome, basis, **detail))  # type: ignore[arg-type]

    index: dict[str, set[int]] = defaultdict(set)
    for app, catalog_name in catalog:
        key = title_key(catalog_name)
        if key:
            index[key].add(app)
    catalog_ids = {app for app, _ in catalog}
    native_igdb_apps = frozenset(app for apps in (native_igdb or {}).values() for app in apps)

    def labels(app: int) -> frozenset[str]:
        return (catalog_platforms or {}).get(app, frozenset())

    groups: dict[int, list[PsnEvidence]] = defaultdict(list)
    native: dict[str, list[PsnEvidence]] = defaultdict(list)
    eligible = 0
    media = 0
    supplemental = 0
    uncertain: set[int] = set()
    for row in rows:
        if row.kind != "game":
            continue
        category = row.data.get("category")
        name = row.data.get("name")
        if not isinstance(name, str) or not title_key(name):
            decide(row, "excluded", "unnamed")
            continue
        trophy_only = category == "psn_trophy_game" and row.source_key.startswith("trophy-title:")
        key = title_key(name)
        hits = index.get(key, set())
        basis = "exact_title"
        if not hits and key in _ALIASES:
            hits = index.get(title_key(_ALIASES[key]), set())
            basis = "edition_alias"
        if category not in GAME_CATEGORIES and not trophy_only:
            if isinstance(category, str) and (
                "media" in category
                or category in {"ps4_videoservice_web_app", "ps4_nongame_mini_app"}
            ):
                media += 1
                decide(row, "excluded", "media")
                continue
            if category not in (None, "unknown") or not (
                is_known_playstation_game(name) or len(hits) == 1
            ):
                decide(row, "excluded", "not_game")
                continue
        if trophy_only:
            supplemental += 1
            hits = set()  # A trophy title/platform cannot establish a modern catalog release.
        else:
            eligible += 1
        # The PS4 original is not the PS5/PC rebuild, even with an exact title.
        original_until_dawn = category == "ps4_game" and key == title_key("Until Dawn")
        entry = lookup_playstation_catalog(name)
        native_hit = None
        evidence_platform = None
        if entry is not None and playstation_ids and entry.catalog_id in playstation_ids:
            platforms = (
                {"PS4"}
                if category == "ps4_game"
                else {"PS5"}
                if category == "ps5_native_game"
                else set(re.findall(r"PS[345]", str(row.data.get("trophyTitlePlatform", ""))))
                if trophy_only
                else set()
            )
            # Category/version must positively support this release. Trophy names
            # alone cannot join PS3 originals onto PS4/PS5 remakes or reissues.
            pc_equivalent = category == "pspc_game" and bool(entry.steam_names)
            published_id = playstation_ids[entry.catalog_id]
            # Missing Sony categories can retain a previously exact Steam join,
            # but only for the published positive identity and reviewed release.
            unknown_equivalent = (
                category in (None, "unknown")
                and published_id > 0
                and index.get(key) == {published_id}
                and key in {title_key(steam_name) for steam_name in entry.steam_names}
            )
            if (
                (platforms and platforms <= set(entry.platforms))
                or pc_equivalent
                or unknown_equivalent
            ):
                native_hit = published_id
                hits = {native_hit}
                # Identity provenance only (taste keeps the join above). A release
                # needs one positive platform: the category, a trophy set listing
                # exactly one platform, or (unknown category) Sony's title ID prefix.
                evidence = platforms if platforms <= set(entry.platforms) else set()
                if trophy_only and evidence != _listed_platforms(row):
                    evidence = set()  # The set is shared with another release (PC/Vita/PS3).
                prefix = None
                if unknown_equivalent and not evidence:
                    title_id = str(row.data.get("titleId", row.source_key))
                    prefix = _TITLE_PLATFORMS.get(title_id[:4])
                    evidence = {prefix} if prefix in entry.platforms else set()
                evidence_platform = next(iter(evidence)) if len(evidence) == 1 else None
                basis = "reviewed_release" if evidence_platform else "reviewed_game"
                if prefix is not None and prefix not in entry.platforms:
                    # Sony's own title ID contradicts the reviewed release platforms.
                    basis = "platform_conflict"
            elif entry.catalog_id == "playstation:until-dawn-2015" and (
                category in {"ps5_native_game", "pspc_game"} or platforms == {"PS5"}
            ):
                # Sony and Steam share the remake's display title with the PS4
                # original. The exact positive Steam identity is the remake;
                # publishing the original must not shadow that existing join.
                hits = {app for app in index.get(key, ()) if app > 0}
                basis = "exact_title"
            else:
                hits = set()
        # IGDB-driven joins, after the name and registry joins fail. A reviewed entry that is
        # published keeps its registry decision either way.
        igdb_outcome: tuple[str, tuple[int, ...]] | None = None
        registry_published = bool(
            entry is not None and playstation_ids and entry.catalog_id in playstation_ids
        )
        if native_hit is None and not registry_published and not original_until_dawn:
            listed = _listed_platforms(row)
            if len(hits) == 1:
                only = next(iter(hits))
                # A name hit on an IGDB-native row proves the title, not the platform.
                if only in native_igdb_apps and not psn_platform_ok(
                    category, trophy_only, listed, labels(only)
                ):
                    uncertain.add(only)
                    hits = set()
                    igdb_outcome = ("platform_conflict", (only,))
            elif (record := identified_record(console_metadata, "playstation", key)) is not None:
                natives = (
                    (native_igdb or {}).get(record.igdb_game_id, ())
                    if record.igdb_game_id is not None
                    else ()
                )
                if len(natives) == 1:
                    only = natives[0]
                    if psn_platform_ok(category, trophy_only, listed, labels(only)):
                        if only not in hits:
                            uncertain.update(hits)  # nothing says which same-named row
                        hits = {only}
                        evidence = (
                            {"PS4"}
                            if category == "ps4_game"
                            else {"PS5"}
                            if category == "ps5_native_game"
                            else listed
                            if trophy_only
                            else set()
                        )
                        evidence_platform = next(iter(evidence)) if len(evidence) == 1 else None
                        basis = "igdb_release" if evidence_platform else "igdb_game"
                    else:
                        uncertain.add(only)
                        hits = set()
                        igdb_outcome = ("platform_conflict", (only,))
                else:
                    steam = None if trophy_only else steam_join(record, catalog_ids)
                    if steam is not None:
                        if steam not in hits:
                            uncertain.update(hits)
                        hits = {steam}
                        basis = "igdb_steam_release"
                    elif len(natives) > 1:
                        uncertain.update(natives)
                        igdb_outcome = ("ambiguous_igdb", tuple(sorted(natives)))
        if len(hits) == 1 and (not original_until_dawn or native_hit is not None):
            groups[next(iter(hits))].append(row)
            if trophy_only:
                eligible += 1
                supplemental -= 1
            joined = next(iter(hits))
            decide(
                row,
                "joined",
                basis,
                app_id=joined,
                platform=evidence_platform,
                candidates=(joined,) if basis == "platform_conflict" else (),
            )
        else:
            # An exact reviewed title still contradicts a claim that this game
            # is absent from history, even when its release cannot safely join.
            if igdb_outcome is not None:
                decide(row, "native", igdb_outcome[0], candidates=igdb_outcome[1])
            elif entry is not None and playstation_ids and entry.catalog_id in playstation_ids:
                uncertain.add(playstation_ids[entry.catalog_id])
                decide(
                    row,
                    "native",
                    "uncertain_release",
                    candidates=(playstation_ids[entry.catalog_id],),
                )
            elif original_until_dawn and hits:
                decide(row, "native", "original_guard")  # Never the same-named remake.
            elif len(hits) > 1:
                decide(row, "native", "ambiguous_title", candidates=tuple(sorted(hits)))
            else:
                decide(row, "native", "no_match")
            # Reviewed metadata, then the reviewed catalog entry, then a cited IGDB record.
            metadata = (
                lookup_playstation_metadata(name)
                or entry
                or identified_record(console_metadata, "playstation", title_key(name))
            )
            identity = title_key(metadata.name if metadata else name)
            if original_until_dawn:
                identity += ":ps4-original"
            if trophy_only:
                # A surviving trophy record was not proven to be the same
                # release as an observed game. Keep its platform identity.
                identity += ":trophy:" + title_key(
                    str(row.data.get("trophyTitlePlatform") or "unknown")
                )
            native[identity].append(row)
    games = []
    for app, members in sorted(groups.items()):
        seconds = [r.data.get("playtime_seconds") for r in members]
        # Regional/PS4/PS5/PC histories can overlap; max is a conservative bound.
        minutes = max((s for s in seconds if type(s) is int and s >= 0), default=0) / 60
        observations = tuple(
            (r.observed_at, t)
            for r in members
            if (t := _time(r.data.get("lastPlayedDateTime"))) is not None
        )
        dates = [played for _, played in observations]
        games.append(
            ConnectedGame(
                app,
                minutes,
                max(dates, default=None),
                max(r.observed_at for r in members),
                tuple(sorted(r.source_key for r in members)),
                observations,
            )
        )
    native_games = []
    for identity, members in sorted(native.items()):
        names = sorted(str(r.data["name"]) for r in members)
        # Reviewed title attributes can support taste without proving that the
        # contradictory provider platform owns this particular catalog release.
        metadata = lookup_playstation_metadata(names[0]) or lookup_playstation_catalog(names[0])
        if metadata is None:
            # The same fallback order as the identity lookup; spellings that share an
            # identity may differ in provider key, so the first one with a record supplies it.
            metadata = next(
                (
                    record
                    for spelling in names
                    if (
                        record := identified_record(
                            console_metadata, "playstation", title_key(spelling)
                        )
                    )
                ),
                None,
            )
        name = metadata.name if metadata else names[0]
        tags = metadata.tags if metadata else ()
        seconds = [r.data.get("playtime_seconds") for r in members]
        observations = tuple(
            (r.observed_at, t)
            for r in members
            if (t := _time(r.data.get("lastPlayedDateTime"))) is not None
        )
        dates = [played for _, played in observations]
        native_games.append(
            ExternalGameSource(
                source_id=f"playstation:{identity}",
                platform="playstation",
                name=name,
                tags=tags,
                facets=tuple(extract_facets(dict.fromkeys(tags, 1), name)) if metadata else (),
                playtime_minutes=max((s for s in seconds if type(s) is int and s >= 0), default=0)
                / 60,
                source_keys=tuple(sorted(r.source_key for r in members)),
                observed_at=max(r.observed_at for r in members),
                last_played_at=max(dates, default=None),
                metadata_source_urls=metadata.source_urls if metadata else (),
                play_observations=observations,
            )
        )
    return ConnectedHistory(
        tuple(games),
        eligible,
        sum(map(len, groups.values())),
        len(rows) - eligible - supplemental,
        tuple(native_games),
        media,
        sum(
            all(key.startswith("trophy-title:") for key in game.source_keys)
            for game in native_games
        )
        + sum(all(key.startswith("trophy-title:") for key in game.source_keys) for game in games),
        frozenset(uncertain.difference(groups)),
    )


@dataclass(frozen=True)
class ConnectedProjection:
    """The profile's history projection plus the per-record decisions behind it."""

    history: ConnectedHistory = field(default_factory=ConnectedHistory)
    decisions: Mapping[str, RowDecision] = field(default_factory=dict)
    trophies: TrophyTitleClassification = field(default_factory=TrophyTitleClassification)
    game_rows: tuple[PsnEvidence, ...] = ()
    title_rows: tuple[PsnEvidence, ...] = ()


def project_connected(
    rows: Sequence[PsnEvidence],
    catalog: Sequence[tuple[int, str, str | None]],
    *,
    console_metadata: ConsoleMetadataMap | None = None,
    native_igdb: Mapping[int, tuple[int, ...]] | None = None,
    catalog_platforms: Mapping[int, frozenset[str]] | None = None,
) -> ConnectedProjection:
    """Single source of the connected projection for profiles and identities."""
    games = tuple(row for row in rows if row.kind == "game")
    titles = tuple(row for row in rows if row.kind == "title")
    public_names = [(app, name) for app, name, _ in catalog]
    playstation_ids = {identity: app for app, _, identity in catalog if identity}
    decisions: list[RowDecision] = []
    projected = project_history(
        games,
        public_names,
        playstation_ids=playstation_ids,
        decisions=decisions,
        console_metadata=console_metadata,
        native_igdb=native_igdb,
        catalog_platforms=catalog_platforms,
    )
    trophies = classify_trophy_titles(games, titles, known_game_keys=projected.source_keys)
    if trophies.supplemental:
        decisions = []
        projected = project_history(
            [*games, *trophies.supplemental],
            public_names,
            playstation_ids=playstation_ids,
            decisions=decisions,
            console_metadata=console_metadata,
            native_igdb=native_igdb,
            catalog_platforms=catalog_platforms,
        )
    return ConnectedProjection(
        projected, {d.source_key: d for d in decisions}, trophies, games, titles
    )


async def load_connected_history(
    session: AsyncSession, steam_id: int, generation: UUID | None = None
) -> ConnectedHistory:
    return (await load_connected_projection(session, steam_id, generation)).history


async def load_connected_projection(
    session: AsyncSession, steam_id: int, generation: UUID | None = None
) -> ConnectedProjection:
    if generation is None:
        generation = await session.scalar(
            select(User.auth_generation).where(User.steam_id == steam_id)
        )
    if generation is None:
        return ConnectedProjection()
    from hyperion.profile.xbox_history import (
        XboxProjection,
        load_xbox_rows,
        merge_history,
        project_xbox,
    )

    xbox_titles, xbox_stats, xbox_unlocks = await load_xbox_rows(session, steam_id, generation)
    rows = (
        await session.scalars(
            select(PsnEvidence)
            .join(PsnConnection, PsnConnection.id == PsnEvidence.connection_id)
            .where(
                PsnEvidence.steam_id == steam_id,
                PsnEvidence.auth_generation == generation,
                PsnConnection.steam_id == steam_id,
                PsnConnection.auth_generation == generation,
                PsnEvidence.kind.in_(("game", "title")),
            )
        )
    ).all()
    if not rows and not xbox_titles:
        return ConnectedProjection()
    # Public names/aliases/labels only, never vectors or credentials. No provider I/O.
    # A withdrawn native row is left out entirely, so its joins fall to the Steam row.
    catalog_rows = (
        await session.execute(
            select(
                CatalogGame.app_id,
                CatalogGame.name,
                CatalogGame.playstation_catalog_id,
                CatalogGame.igdb_game_id,
                CatalogGame.platforms,
            )
            .where(CatalogGame.metadata_status != "withdrawn")
            .order_by(CatalogGame.app_id)
        )
    ).all()
    catalog: list[tuple[int, str, str | None]] = [
        (app, name, identity) for app, name, identity, _, _ in catalog_rows
    ]
    by_igdb: dict[int, list[int]] = defaultdict(list)
    catalog_platforms: dict[int, frozenset[str]] = {}
    for app, _, _, igdb_game_id, row_labels in catalog_rows:
        if app < 0 and igdb_game_id is not None:  # a PlayStation-native row with an IGDB game
            by_igdb[igdb_game_id].append(app)
            catalog_platforms[app] = frozenset(row_labels or ())
    native_igdb = {game: tuple(apps) for game, apps in by_igdb.items()}
    # Shared public console records (one small query); never a provider call.
    console_metadata = await load_console_metadata(session)
    projection = (
        project_connected(
            rows,
            catalog,
            console_metadata=console_metadata,
            native_igdb=native_igdb,
            catalog_platforms=catalog_platforms,
        )
        if rows
        else ConnectedProjection()
    )
    xbox = (
        project_xbox(
            xbox_titles,
            xbox_stats,
            [(app, name) for app, name, _ in catalog],
            unlocks=xbox_unlocks,
            console_metadata=console_metadata,
            native_igdb=native_igdb,
        )
        if xbox_titles
        else XboxProjection()
    )
    return replace(projection, history=merge_history(projection.history, xbox))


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
    active = {game.app_id for game in steam_games} | connected.app_ids
    return tuple(
        replace(source, recent_weight=weights.get(source.app_id, 0))
        for source in sources
        if source.app_id in active
    )
