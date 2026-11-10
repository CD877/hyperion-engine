"""PlayStation catalog expansion from IGDB (operator command, no request or worker path).

Part A labels Steam catalog rows that IGDB records as released on PS4 or PS5, so the
PlayStation scope sees them. Every label is backed by a provenance row in
``catalog_igdb_platforms`` citing the IGDB record; nothing is guessed and no tie is broken:
two games claiming one Steam app, two Steam rows sharing one IGDB game, or an existing
canonical id that disagrees all leave the row unlabelled.

Part B publishes PlayStation-native rows (``playstation:igdb-<id>``) for accepted PS4/PS5
games with no Steam release, with tags the ``igdb-tags-v1`` map cites, and withdraws a row
IGDB later invalidates (the row, key, vector, identities and joins stay; retrieval skips it).

Two rules keep one game from being two rows (live evidence, 2026-11-09):

- A Steam row that resolves, directly or through its edition parent, to the IGDB game of an
  IGDB-native row proves that game is on Steam, even when the Steam edition is PC-only and so
  never in the PS4/PS5 walk. The flag pass decides the Steam row as if no native row existed and
  withdraws the native row (``now_on_steam``) in the same run; the native pass then treats any
  game a ``steam_flag`` provenance row resolved to as on Steam, so it is never republished.
  Registry native rows keep owning their game (``native_owned``).
- An expanded game (``game_type`` 10, IGDB's Director's Cut, linked by ``parent_game``) is an
  edition exactly like a ``version_parent`` edition in the NATIVE pass (``edition_parent``): there
  the question is whether a PS-only base should be published beside its expanded game or a
  registry row. In the FLAG pass it is a release of its own (``release_parent``: ``version_parent``
  only, for the group key, the platform union, the parent fetch and ``igdb_parent_game_id``): the
  question there is whether that Steam product is on PS4/PS5, and an expanded game has its own
  platforms (Dark Souls II is not on PS4, Scholar of the First Sin is; Bully: Scholarship Edition
  never was, whatever Bully's re-release did). Grouping it with its original made both
  ``shared_release`` and labelled neither, and its parent's platforms invented labels.
- The native pass leaves an edition to its parent only when the parent is itself a PS4/PS5 game
  in the unfloored name pass (``defers_to_parent``). Catherine: Full Body, an edition of the PS3
  game Catherine, is the only PlayStation game of its line and is decided as a game of its own.

Rules: docs/superpowers/specs/2026-11-09-playstation-catalog-expansion-design.md (5.3, 5.4).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import AsyncIterator, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NamedTuple, Protocol

from sqlalchemy import Row, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.catalog import encoder
from hyperion.catalog.console_metadata import load_tag_vocabulary
from hyperion.catalog.console_titles import ACCEPTED_GAME_TYPES
from hyperion.catalog.feature_contracts import StoreLink
from hyperion.catalog.identities import assign_catalog_identities
from hyperion.catalog.igdb import PLAYSTATION_NAME_FIELDS, PLAYSTATION_WALK_FIELDS, IGDBGameRecord
from hyperion.catalog.igdb_vocabulary import (
    IGDB_TAG_MAP_VERSION,
    keyword_vocabulary,
    map_attributes,
)
from hyperion.catalog.playstation import IGDB_NATIVE_PREFIX, embed_catalog_rows, native_catalog_key
from hyperion.catalog.playstation_registry import registry_title_keys
from hyperion.catalog.store import (
    catalog_feature_from_game,
    ensure_public_features,
    publish_catalog_changes,
)
from hyperion.data_versions import bump_catalog_version
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from hyperion.profile.connected import title_key

PS_LABELS: Mapping[int, str] = {48: "PS4", 167: "PS5"}
EXPANDED_GAME_TYPE = 10
REASK_AFTER = timedelta(days=30)
MIN_NATIVE_TAGS = 3
DEFAULT_MIN_RATINGS = 10
# Steam app ids asked of IGDB per call (the client batches by 250 as well; the pass chunks
# so a failure part-way is a failure of the run, never a half-applied result).
FLAG_BATCH = 250
_EXAMPLES = 25
# Resolutions whose provenance names the IGDB game the Steam row resolved to.
_GROUPED = frozenset({"flagged", "not_on_playstation", "shared_release", "native_owned"})
# Those that prove that game (and its edition parent) is on Steam: IGDB's Steam claim named it,
# nothing is ambiguous or reviewed-registry. The flag pass withdraws a native row on exactly
# these, and the native pass never publishes a game a provenance row holds with one of them, so
# the two passes can never undo each other.
_STEAM_PROOF = frozenset({"flagged", "not_on_playstation", "shared_release"})


class PlaystationIGDB(Protocol):
    async def lookup_steam_games(
        self, app_ids: Sequence[int]
    ) -> dict[int, tuple[IGDBGameRecord, ...]]: ...

    async def games_by_ids(
        self, ids: Sequence[int], *, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> dict[int, IGDBGameRecord]: ...

    def walk_playstation_games(
        self, *, min_ratings: int | None, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> AsyncIterator[IGDBGameRecord]: ...


def edition_parent(record: IGDBGameRecord) -> int | None:
    """The game this record is an edition of, else None: the native pass's rule, in one place.

    IGDB links a GOTY or Complete edition to its game with ``version_parent``, and an expanded
    game (``game_type`` 10, a Director's Cut) with ``parent_game``. ``parent_game`` on any other
    game type is a DLC or bundle link, not an edition. ``version_parent`` wins when both are set.
    Both link one hop, the way every pass reads them."""
    if record.version_parent is not None:
        return record.version_parent
    if record.game_type == EXPANDED_GAME_TYPE:
        return record.parent_game
    return None


def release_parent(record: IGDBGameRecord) -> int | None:
    """The game this Steam release is the same release as, else None: ``version_parent`` only.

    The flag pass asks whether a Steam row is the PS4/PS5 game's own release. A GOTY or Complete
    edition is (``version_parent``: same game, GTA V on two Steam rows is shared). An expanded
    game (``game_type`` 10, ``parent_game``) is a different product with its own platforms:
    Dark Souls II: Scholar of the First Sin is on PS4, Dark Souls II is not, and Bully: Scholarship
    Edition was never on PS4 whatever Bully's re-release did. The native pass asks another
    question (``edition_parent``) and keeps reading both links."""
    return record.version_parent


def defers_to_parent(record: IGDBGameRecord, playstation_ids: frozenset[int]) -> bool:
    """Whether the native pass leaves this edition to its parent's row.

    Only when the parent is itself an accepted PS4/PS5 game in the unfloored name pass
    (``playstation_ids``): then the parent can represent it. An edition whose parent is not a
    PS4/PS5 game (Catherine: Full Body, whose Catherine is a PS3 game) is the only PlayStation
    game of its line, so it is decided as a game of its own."""
    parent = edition_parent(record)
    return parent is not None and parent in playstation_ids


def _editions(records: Iterable[IGDBGameRecord]) -> Iterator[tuple[int, IGDBGameRecord]]:
    for record in records:
        parent = edition_parent(record)
        if parent is not None:
            yield parent, record


class EditionFacts(NamedTuple):
    on_steam: frozenset[int]  # games whose edition or expanded game lists a Steam external
    registry_owned: frozenset[int]  # games whose edition or expanded game is a registry name


def edition_parent_facts(
    records: Iterable[IGDBGameRecord], registry_keys: frozenset[str]
) -> EditionFacts:
    """What the editions and expanded games in ``records`` say about the games they belong to.

    Read over the unfloored name pass: an edition rarely clears the rating floor, yet it can be
    the game's Steam release, or the reviewed registry's row for the game (a Director's Cut)."""
    editions = list(_editions(records))
    return EditionFacts(
        frozenset(parent for parent, record in editions if record.steam_uids),
        frozenset(parent for parent, record in editions if _name_keys(record) & registry_keys),
    )


@dataclass(frozen=True)
class PartResult:
    counts: dict[str, int]
    examples: dict[str, list[str]]  # at most 25 names per resolution
    changed: int  # catalog rows whose content changed (provenance-only writes do not count)


class _Tally:
    def __init__(self) -> None:
        self.counts: dict[str, int] = defaultdict(int)
        self.examples: dict[str, list[str]] = defaultdict(list)
        self.changed = 0

    def record(self, resolution: str, name: str) -> None:
        self.counts[resolution] += 1
        if len(self.examples[resolution]) < _EXAMPLES:
            self.examples[resolution].append(name)

    def result(self) -> PartResult:
        return PartResult(
            dict(self.counts), {k: list(v) for k, v in self.examples.items()}, self.changed
        )


# ---------------------------------------------------------------------------
# Part A: Steam rows
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SteamFlagDecision:
    app_id: int
    resolution: str
    record: IGDBGameRecord | None = None
    parent: IGDBGameRecord | None = None
    labels: tuple[str, ...] = ()


def _group_key(record: IGDBGameRecord) -> int:
    """A ``version_parent`` edition and the game it belongs to are one release: the parent's id.
    An expanded game is a release of its own (``release_parent``)."""
    return release_parent(record) or record.game_id


def _parent_keys(parent: IGDBGameRecord | None) -> set[str]:
    return _name_keys(parent) if parent is not None else set()


def _labels(record: IGDBGameRecord, parent: IGDBGameRecord | None) -> tuple[str, ...]:
    platforms = set(record.platforms) | set(parent.platforms if parent else ())
    return tuple(PS_LABELS[p] for p in sorted(platforms & PS_LABELS.keys()))


def decide_steam_flags(
    app_ids: Sequence[int],
    claims: Mapping[int, tuple[IGDBGameRecord, ...]],
    parents: Mapping[int, IGDBGameRecord],
    *,
    native_igdb_ids: frozenset[int],
    existing_igdb: Mapping[int, int | None],
    known_groups: Mapping[int, int] | None = None,
    registry_keys: frozenset[str] = frozenset(),
) -> list[SteamFlagDecision]:
    """Pure decision per Steam app id, spec 5.3 steps 3 to 6.

    ``claims`` holds every game claiming each app id; ``parents`` the ``version_parent`` records
    (``release_parent``) fetched by id;
    ``native_igdb_ids`` the IGDB ids the reviewed registry's native rows carry (an IGDB-native
    row is not an owner: a Steam row resolving to its game proves it is on Steam, and the
    caller withdraws that row instead); ``existing_igdb`` each row's own ``igdb_game_id``.
    ``known_groups`` maps Steam rows outside this batch, already checked, to the IGDB game they
    resolved to: a game is shared when two Steam catalog rows resolve to it, whenever each was
    checked.
    ``registry_keys`` are the reviewed registry's name, alias and Steam-name keys: registry rows
    carry no IGDB id, so a game whose own name (or its parent's, for an edition) is one of
    them is owned by that registry row exactly as a native IGDB row would own it."""
    batch = set(app_ids)
    resolved: dict[int, tuple[IGDBGameRecord, IGDBGameRecord | None, int]] = {}
    out: dict[int, SteamFlagDecision] = {}
    for app in app_ids:
        accepted = {r.game_id: r for r in claims.get(app, ()) if r.game_type in ACCEPTED_GAME_TYPES}
        if not accepted:
            out[app] = SteamFlagDecision(app, "no_match")
        elif len(accepted) > 1:
            out[app] = SteamFlagDecision(app, "ambiguous")
        else:
            record = next(iter(accepted.values()))
            link = release_parent(record)
            parent = parents.get(link) if link is not None else None
            resolved[app] = (record, parent, _group_key(record))
    members: dict[int, set[int]] = defaultdict(set)
    for app, (_, _, group) in resolved.items():
        members[group].add(app)
    for app, group in (known_groups or {}).items():
        if app not in batch:
            members[group].add(app)
    for app, (record, parent, group) in resolved.items():
        labels = _labels(record, parent)
        existing = existing_igdb.get(app)
        if len(members[group]) > 1:
            out[app] = SteamFlagDecision(app, "shared_release", record, parent)
        elif {record.game_id, group} & native_igdb_ids or (
            registry_keys and (_name_keys(record) | _parent_keys(parent)) & registry_keys
        ):
            out[app] = SteamFlagDecision(app, "native_owned", record, parent)
        elif existing is not None and existing not in (record.game_id, group):
            # canonical-ids broke a tie by lowest id; a different game than IGDB's Steam
            # claim is not something this command settles.
            out[app] = SteamFlagDecision(app, "ambiguous", record, parent)
        elif not labels:
            out[app] = SteamFlagDecision(app, "not_on_playstation", record, parent)
        else:
            out[app] = SteamFlagDecision(app, "flagged", record, parent, labels)
    return [out[app] for app in app_ids]


def _platforms_after(
    current: Sequence[str], previous_added: Sequence[str], labels: Sequence[str]
) -> tuple[list[str], list[str]]:
    """(row platforms, labels this command added). A flagged row carries ``PC`` first and the
    PS labels; every one of them the row did not already carry is recorded as added, and only
    those may later be removed, so a flag then an unflag restores the original list exactly.
    A label the row carried on its own is never claimed or removed. Labels are only ever
    inserted (PC at the front when absent, missing PS labels at the end), never reordered."""
    wanted = {"PC", *labels} if labels else set()
    stale = set(previous_added) - wanted
    kept = [p for p in current if p not in stale]
    added = sorted((set(previous_added) & wanted) | (wanted - set(current)))
    if not wanted:
        return kept, []
    result = list(kept)
    if "PC" not in result:
        result.insert(0, "PC")
    result += sorted(wanted - set(result))
    return result, added


def _is_due(prov: CatalogIgdbPlatform | None, now: datetime, refresh: bool) -> bool:
    if prov is None or refresh or prov.resolution == "native_owned":
        return True
    return now - prov.checked_at > REASK_AFTER


def _igdb_native_id(catalog_id: str | None) -> int | None:
    """The IGDB game id an IGDB-native row (``playstation:igdb-<id>``) was published for."""
    if not catalog_id or not catalog_id.startswith(IGDB_NATIVE_PREFIX):
        return None
    suffix = catalog_id[len(IGDB_NATIVE_PREFIX) :]
    return int(suffix) if suffix.isdecimal() else None


async def _withdraw_native_rows(
    session: AsyncSession,
    withdrawals: Mapping[int, str],
    rows: Mapping[int, Row[Any]],
    provenance: dict[int, CatalogIgdbPlatform],
    *,
    now: datetime,
    tally: _Tally,
) -> set[int]:
    """Withdraw IGDB-native rows (app id to reason): the labels this command added come off,
    ``metadata_status`` becomes ``withdrawn`` and the provenance row says why. The row, key,
    vector, identities and joins stay; nothing is deleted. Returns the catalog rows changed."""
    changed: set[int] = set()
    for app_id, reason in sorted(withdrawals.items()):
        row = rows[app_id]
        prior = provenance.get(app_id)
        ours = set(prior.added_platforms if prior else PS_LABELS.values())
        remaining = [p for p in row.platforms if p not in ours]
        if await publish_catalog_changes(
            session, app_id, {"metadata_status": "withdrawn", "platforms": remaining}, bump=False
        ):
            changed.add(app_id)
        if prior is None:
            prior = CatalogIgdbPlatform(
                app_id=app_id, origin="igdb_native", resolution="withdrawn", checked_at=now
            )
            session.add(prior)
            provenance[app_id] = prior
        prior.resolution = "withdrawn"
        prior.withdrawn_reason = reason
        prior.added_platforms = []
        prior.checked_at = now
        tally.record("withdrawn", row.name)
    return changed


async def _bulk_update(session: AsyncSession, pending: Mapping[int, dict[str, object]]) -> None:
    """One UPDATE per 1000 changed rows, by primary key: platforms and the IGDB id only.

    Platform labels never feed the encoder input, so no hash or vector is touched; the
    catalog-version bump stays the caller's, once per run."""
    stamp = datetime.now(UTC)
    rows = [
        {"app_id": app, "updated_at": stamp, **values} for app, values in sorted(pending.items())
    ]
    for start in range(0, len(rows), 1000):
        await session.execute(update(CatalogGame), rows[start : start + 1000])


async def run_flag_pass(
    session: AsyncSession,
    client: PlaystationIGDB,
    *,
    now: datetime,
    refresh: bool,
    limit: int | None,
) -> PartResult:
    """Check every due Steam catalog row against IGDB and label or unlabel it.

    A Steam row that resolves (directly, or through its edition parent) to the IGDB game of a
    live IGDB-native row proves that game is on Steam: the Steam row is decided as if no native
    row existed and the native row is withdrawn as ``now_on_steam`` in this run, when the
    decision is one the native pass trusts as proof (flagged, not_on_playstation,
    shared_release). A registry native row still owns its game. Withdrawn rows count under
    ``withdrawn``.

    The caller owns the transaction and the catalog-version bump."""
    rows = (
        await session.execute(
            select(
                CatalogGame.app_id,
                CatalogGame.name,
                CatalogGame.igdb_game_id,
                CatalogGame.platforms,
            )
            .where(CatalogGame.app_id > 0, CatalogGame.playstation_catalog_id.is_(None))
            .order_by(CatalogGame.app_id)
        )
    ).all()
    by_app = {row.app_id: row for row in rows}
    provenance = {p.app_id: p for p in (await session.scalars(select(CatalogIgdbPlatform))).all()}
    live_native = (
        await session.execute(
            select(
                CatalogGame.app_id,
                CatalogGame.name,
                CatalogGame.platforms,
                CatalogGame.igdb_game_id,
                CatalogGame.playstation_catalog_id,
            )
            .where(CatalogGame.app_id < 0, CatalogGame.metadata_status != "withdrawn")
            .order_by(CatalogGame.app_id)
        )
    ).all()
    # An IGDB-native row is withdrawn when IGDB's Steam claim names its game; every other
    # native row (the reviewed registry's) owns the game it carries.
    igdb_native: dict[int, Row[Any]] = {}
    native_ids: set[int] = set()
    for native_row in live_native:
        igdb_id = _igdb_native_id(native_row.playstation_catalog_id)
        if igdb_id is not None:
            igdb_native[igdb_id] = native_row
        elif native_row.igdb_game_id is not None:
            native_ids.add(native_row.igdb_game_id)
    reserved = registry_title_keys()
    tally = _Tally()
    pending: dict[int, dict[str, object]] = {}

    due: list[int] = []
    owned: list[int] = []
    for row in rows:
        if not _is_due(provenance.get(row.app_id), now, refresh):
            continue
        (owned if title_key(row.name) in reserved else due).append(row.app_id)
    if limit is not None:
        due = due[:limit]

    claims: dict[int, tuple[IGDBGameRecord, ...]] = {}
    for i in range(0, len(due), FLAG_BATCH):
        claims.update(await client.lookup_steam_games(due[i : i + FLAG_BATCH]))
    parent_ids = sorted(
        {
            link
            for found in claims.values()
            for r in found
            if r.game_type in ACCEPTED_GAME_TYPES and (link := release_parent(r)) is not None
        }
    )
    parents: dict[int, IGDBGameRecord] = {}
    for i in range(0, len(parent_ids), FLAG_BATCH):
        parents.update(await client.games_by_ids(parent_ids[i : i + FLAG_BATCH]))

    batch = set(due) | set(owned)
    known_groups = {
        app: prov.igdb_parent_game_id or prov.igdb_game_id
        for app, prov in provenance.items()
        if prov.origin == "steam_flag"
        and app not in batch
        and prov.igdb_game_id is not None
        and prov.resolution in _GROUPED
    }
    decisions = [SteamFlagDecision(app, "registry_owned") for app in owned]
    decisions += decide_steam_flags(
        due,
        claims,
        parents,
        native_igdb_ids=frozenset(native_ids),
        existing_igdb={app: by_app[app].igdb_game_id for app in due},
        known_groups=known_groups,
        registry_keys=reserved,
    )
    # The Steam claim names the game, so that game is on Steam and the native row for it (or
    # for the game an edition belongs to) is a duplicate. Only the resolutions the native pass
    # trusts next run count (_STEAM_PROOF): an ambiguous or registry-owned decision proves
    # nothing there, and a row withdrawn on it would be republished and withdrawn again.
    proven: dict[int, str] = {}
    for decision in decisions:
        if decision.record is None or decision.resolution not in _STEAM_PROOF:
            continue
        for igdb_id in {decision.record.game_id, _group_key(decision.record)}:
            if igdb_id in igdb_native:
                proven[igdb_native[igdb_id].app_id] = "now_on_steam"
    for decision in sorted(decisions, key=lambda d: d.app_id):
        row = by_app[decision.app_id]
        prov = provenance.get(decision.app_id)
        platforms, added = _platforms_after(
            row.platforms, prov.added_platforms if prov else (), decision.labels
        )
        igdb_game_id = row.igdb_game_id
        if decision.resolution == "flagged" and igdb_game_id is None and decision.record:
            igdb_game_id = decision.record.game_id
        if platforms != list(row.platforms) or igdb_game_id != row.igdb_game_id:
            pending[decision.app_id] = {"platforms": platforms, "igdb_game_id": igdb_game_id}
        record, parent = decision.record, decision.parent
        union = set(record.platforms if record else ()) | set(parent.platforms if parent else ())
        values: dict[str, object] = {
            "origin": "steam_flag",
            "resolution": decision.resolution,
            "igdb_game_id": record.game_id if record else None,
            "igdb_parent_game_id": release_parent(record) if record else None,
            "igdb_url": (record.url or None) if record else None,
            "igdb_game_type": record.game_type if record else None,
            "igdb_platforms": sorted(union),
            "added_platforms": added,
            "playstation_store_url": None,
            "tag_map_version": None,
            "withdrawn_reason": None,
            "checked_at": now,
        }
        if prov is None:
            session.add(CatalogIgdbPlatform(app_id=decision.app_id, **values))
        else:
            for name, value in values.items():
                setattr(prov, name, value)
        tally.record(decision.resolution, row.name)

    # A game two rows share is flagged on neither: a row checked in an earlier run that is
    # now one of two takes its label back, without being asked again.
    shared = {
        _group_key(d.record) for d in decisions if d.resolution == "shared_release" and d.record
    }
    for app, group in sorted(known_groups.items()):
        prov = provenance[app]
        if group not in shared or prov.resolution != "flagged":
            continue
        row = by_app[app]
        platforms, _ = _platforms_after(row.platforms, prov.added_platforms, ())
        if platforms != list(row.platforms):
            pending[app] = {"platforms": platforms, "igdb_game_id": row.igdb_game_id}
        prov.resolution = "shared_release"
        prov.added_platforms = []
        tally.record("shared_release", row.name)
    await _bulk_update(session, pending)
    withdrawn = await _withdraw_native_rows(
        session,
        proven,
        {live.app_id: live for live in igdb_native.values()},
        provenance,
        now=now,
        tally=tally,
    )
    tally.changed = len(pending) + len(withdrawn)
    await session.flush()
    return tally.result()


# ---------------------------------------------------------------------------
# Part B: PlayStation-native rows
# ---------------------------------------------------------------------------


def native_catalog_id(igdb_game_id: int) -> str:
    return f"{IGDB_NATIVE_PREFIX}{igdb_game_id}"


def cover_url_for(image_id: str | None) -> str:
    if not image_id:
        return ""
    return f"https://images.igdb.com/igdb/image/upload/t_cover_big/{image_id}.jpg"


def _store_link_ok(url: str) -> bool:
    try:
        StoreLink("playstation", url)
    except ValueError:
        return False
    return True


def choose_store_url(record: IGDBGameRecord) -> str | None:
    """The one PlayStation Store link IGDB's own entries support, else None.

    Entries the Store host check rejects (http, another host, a port) are dropped first;
    then the PS5 entry is preferred, else PS4, else an entry with no platform. More than one
    distinct link for the chosen platform means no link: provenance is never guessed."""
    valid = [
        (platform, url) for platform, url in record.playstation_store_urls if _store_link_ok(url)
    ]
    for wanted in (167, 48, None):
        urls = list(dict.fromkeys(url for platform, url in valid if platform == wanted))
        if urls:
            return urls[0] if len(urls) == 1 else None
    return None


@dataclass(frozen=True)
class NativeDecision:
    record: IGDBGameRecord
    resolution: str  # published, edition, on_steam, registry_owned, ambiguous, too_few_tags,
    # unnamed or key_collision
    tags: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()


def _name_keys(record: IGDBGameRecord) -> set[str]:
    keys = {title_key(name) for name in (record.name, *record.alternative_names)}
    keys.discard("")
    return keys


def count_name_keys(
    records: Sequence[IGDBGameRecord], playstation_ids: frozenset[int] | None = None
) -> dict[str, int]:
    """Distinct games per name key, over names and alternative names, counting no edition that
    defers to its PS4/PS5 parent (``defers_to_parent``; ``playstation_ids`` defaults to the
    games in ``records``). A key made only of symbols is not a name and is never counted."""
    ids = playstation_ids if playstation_ids is not None else frozenset(r.game_id for r in records)
    games: dict[str, set[int]] = defaultdict(set)
    for record in records:
        if defers_to_parent(record, ids):
            continue
        for key in _name_keys(record):
            games[key].add(record.game_id)
    return {key: len(ids) for key, ids in games.items()}


def decide_native_rows(
    records: Sequence[IGDBGameRecord],
    *,
    name_counts: Mapping[str, int],
    reserved_keys: frozenset[str],
    taken_app_ids: frozenset[int],
    own_app_ids: frozenset[int],
    vocabulary: frozenset[str],
    keyword_vocab: Mapping[str, str],
    edition_on_steam: frozenset[int] = frozenset(),
    edition_registry_owned: frozenset[int] = frozenset(),
    steam_proven: frozenset[int] = frozenset(),
    playstation_ids: frozenset[int] | None = None,
) -> list[NativeDecision]:
    """Pure decision per walked IGDB game, spec 5.4 steps 2 and 3.

    Skip order: edition, unnamed, on_steam, registry_owned, ambiguous, too_few_tags,
    key_collision. ``reserved_keys`` are the registry's and every other catalog row's name
    keys; ``name_counts`` come from the unfloored name pass; ``taken_app_ids`` are the
    catalog keys in use and ``own_app_ids`` the command's own native rows among them.
    An edition is a ``version_parent`` edition or an expanded game (``edition_parent``); it is
    skipped as ``edition`` only when its parent is a PS4/PS5 game too (``defers_to_parent``,
    ``playstation_ids`` being the unfloored name pass; default: the games in ``records``),
    otherwise it is decided like any other game.
    ``edition_on_steam`` are the parents of editions with a Steam external, and
    ``edition_registry_owned`` the parents of editions carrying a reviewed registry name, both
    read from the unfloored name pass (``edition_parent_facts``): editions rarely clear the
    rating floor, an edition on Steam is the game's Steam release, and a Director's Cut the
    registry reviewed is the registry's row for the game. ``steam_proven`` are the IGDB games
    a Steam catalog row has already resolved to (flag-pass provenance): on Steam, though no
    PS4/PS5 record shows it (the Steam edition is PC-only)."""
    edition_on_steam = edition_on_steam | edition_parent_facts(records, frozenset()).on_steam
    if playstation_ids is None:
        playstation_ids = frozenset(r.game_id for r in records)
    claimed: set[int] = set()
    out: list[NativeDecision] = []
    for record in records:
        key = title_key(record.name)
        if defers_to_parent(record, playstation_ids):
            out.append(NativeDecision(record, "edition"))
        elif not key:
            out.append(NativeDecision(record, "unnamed"))
        elif (
            record.steam_uids
            or record.game_id in edition_on_steam
            or record.game_id in steam_proven
        ):
            out.append(NativeDecision(record, "on_steam"))
        elif _name_keys(record) & reserved_keys or record.game_id in edition_registry_owned:
            out.append(NativeDecision(record, "registry_owned"))
        elif name_counts.get(key, 0) > 1:
            out.append(NativeDecision(record, "ambiguous"))
        else:
            tags = map_attributes(
                genres=record.genres,
                themes=record.themes,
                player_perspectives=record.player_perspectives,
                game_modes=record.game_modes,
                keywords=record.keywords,
                vocabulary=vocabulary,
                keyword_vocab=keyword_vocab,
            )
            app_id = native_catalog_key(native_catalog_id(record.game_id))
            labels = tuple(PS_LABELS[p] for p in sorted(set(record.platforms) & PS_LABELS.keys()))
            if len(tags) < MIN_NATIVE_TAGS:
                out.append(NativeDecision(record, "too_few_tags"))
            elif not labels:
                continue  # the walk only returns PS4/PS5 games; nothing to publish or report
            elif (app_id in taken_app_ids and app_id not in own_app_ids) or app_id in claimed:
                out.append(NativeDecision(record, "key_collision"))
            else:
                claimed.add(app_id)
                out.append(NativeDecision(record, "published", tags, labels))
    return out


def _withdraw_reason_for(resolution: str) -> str | None:
    # A published row that has become an edition of another game is that game's duplicate:
    # withdrawn as ambiguous, like a name another game shares.
    return {
        "on_steam": "now_on_steam",
        "registry_owned": "registry_owned",
        "ambiguous": "ambiguous",
        "edition": "ambiguous",
    }.get(resolution)


def _fetched_withdraw_reason(
    record: IGDBGameRecord | None,
    reserved_keys: frozenset[str],
    name_counts: Mapping[str, int],
    edition_on_steam: frozenset[int] = frozenset(),
    edition_registry_owned: frozenset[int] = frozenset(),
    steam_proven: frozenset[int] = frozenset(),
    playstation_ids: frozenset[int] = frozenset(),
) -> str | None:
    """Why a published row the floored walk did not return must be withdrawn, else None.
    Below the rating floor alone is never a reason; neither is being an edition of a game that
    is no PS4/PS5 game (``defers_to_parent``)."""
    if (
        record is None
        or record.game_type not in ACCEPTED_GAME_TYPES
        or not set(record.platforms) & PS_LABELS.keys()
    ):
        return "no_longer_on_playstation"
    if defers_to_parent(record, playstation_ids):
        return "ambiguous"
    if record.steam_uids or record.game_id in edition_on_steam or record.game_id in steam_proven:
        return "now_on_steam"
    if _name_keys(record) & reserved_keys or record.game_id in edition_registry_owned:
        return "registry_owned"
    if name_counts.get(title_key(record.name), 0) > 1:
        return "ambiguous"
    return None


async def _load_games(session: AsyncSession, app_ids: Sequence[int]) -> list[CatalogGame]:
    games: list[CatalogGame] = []
    for start in range(0, len(app_ids), 500):
        chunk = app_ids[start : start + 500]
        games += list(
            (
                await session.scalars(
                    select(CatalogGame)
                    .where(CatalogGame.app_id.in_(chunk))
                    .execution_options(populate_existing=True)
                )
            ).all()
        )
    return sorted(games, key=lambda g: g.app_id)


async def run_native_pass(
    session: AsyncSession,
    client: PlaystationIGDB,
    *,
    now: datetime,
    min_ratings: int,
    limit: int | None,
) -> PartResult:
    """Publish IGDB-cited PlayStation-native rows and withdraw the ones IGDB invalidated.

    The caller owns the transaction and the catalog-version bump. ``limit`` caps new
    publications only; rows already published are always refreshed or withdrawn."""
    tally = _Tally()
    changed: set[int] = set()
    # The name pass runs over every accepted PS4/PS5 game, not just those above the floor: a
    # popular game sharing a name with an obscure one is ambiguous all the same.
    name_records = [
        record
        async for record in client.walk_playstation_games(
            min_ratings=None, fields=PLAYSTATION_NAME_FIELDS
        )
    ]
    # Every game the name pass returned is an accepted PS4/PS5 game: the games an edition can
    # defer to, whatever the rating floor says of the walk below.
    playstation_ids = frozenset(record.game_id for record in name_records)
    name_counts = count_name_keys(name_records, playstation_ids)
    registry = registry_title_keys()
    facts = edition_parent_facts(name_records, registry)
    walked = [
        record
        async for record in client.walk_playstation_games(
            min_ratings=min_ratings, fields=PLAYSTATION_WALK_FIELDS
        )
    ]

    games = (
        await session.execute(
            select(
                CatalogGame.app_id,
                CatalogGame.name,
                CatalogGame.platforms,
                CatalogGame.playstation_catalog_id,
                CatalogGame.metadata_status,
            )
        )
    ).all()
    own = {
        g.app_id: g
        for g in games
        if (g.playstation_catalog_id or "").startswith(IGDB_NATIVE_PREFIX)
    }
    reserved = (registry | {title_key(g.name) for g in games if g.app_id not in own}) - {""}
    # A Steam catalog row the flag pass resolved to a game proves it is on Steam, though the
    # Steam edition is PC-only and so never in this PS4/PS5 walk.
    steam_proven = frozenset(
        igdb_id
        for proof in (
            await session.scalars(
                select(CatalogIgdbPlatform).where(
                    CatalogIgdbPlatform.origin == "steam_flag",
                    CatalogIgdbPlatform.resolution.in_(sorted(_STEAM_PROOF)),
                )
            )
        ).all()
        for igdb_id in (proof.igdb_game_id, proof.igdb_parent_game_id)
        if igdb_id is not None
    )
    vocabulary = await load_tag_vocabulary(session)
    decisions = decide_native_rows(
        walked,
        name_counts=name_counts,
        reserved_keys=frozenset(reserved),
        taken_app_ids=frozenset(g.app_id for g in games),
        own_app_ids=frozenset(own),
        vocabulary=vocabulary,
        keyword_vocab=keyword_vocabulary(vocabulary),
        edition_on_steam=facts.on_steam,
        edition_registry_owned=facts.registry_owned,
        steam_proven=steam_proven,
        playstation_ids=playstation_ids,
    )
    provenance = {
        p.app_id: p
        for p in (
            await session.scalars(
                select(CatalogIgdbPlatform).where(CatalogIgdbPlatform.origin == "igdb_native")
            )
        ).all()
    }

    # Publish or refresh.
    published: list[tuple[NativeDecision, int, str | None]] = []
    new_rows = 0
    for decision in decisions:
        if decision.resolution != "published":
            tally.record(decision.resolution, decision.record.name)
            continue
        record = decision.record
        app_id = native_catalog_key(native_catalog_id(record.game_id))
        is_new = app_id not in own
        if is_new and limit is not None and new_rows >= limit:
            continue
        new_rows += is_new
        store_url = choose_store_url(record)
        values: dict[str, object] = {
            "catalog_id": native_catalog_id(record.game_id),
            "playstation_catalog_id": native_catalog_id(record.game_id),
            "name": record.name,
            "tags": dict.fromkeys(decision.tags, 1),
            "platforms": list(decision.labels),
            "cover_url": cover_url_for(record.cover_image_id),
            "store_links": [{"provider": "playstation", "url": store_url}] if store_url else [],
            "igdb_game_id": record.game_id,
            "metadata_status": "ready",
        }
        if is_new:
            session.add(
                CatalogGame(
                    app_id=app_id,
                    positive=0,
                    negative=0,
                    owners_min=0,
                    avg_playtime_forever=0,
                    **values,
                )
            )
            changed.add(app_id)
        elif await publish_catalog_changes(session, app_id, values, bump=False):
            changed.add(app_id)
        published.append((decision, app_id, store_url))
        tally.record("published", record.name)
    await session.flush()
    for decision, app_id, store_url in published:
        record = decision.record
        fields: dict[str, object] = {
            "origin": "igdb_native",
            "resolution": "published",
            "igdb_game_id": record.game_id,
            "igdb_parent_game_id": None,
            "igdb_url": record.url or None,
            "igdb_game_type": record.game_type,
            "igdb_platforms": sorted(record.platforms),
            "added_platforms": list(decision.labels),
            "playstation_store_url": store_url,
            "tag_map_version": IGDB_TAG_MAP_VERSION,
            "withdrawn_reason": None,
            "checked_at": now,
        }
        existing = provenance.get(app_id)
        if existing is None:
            created = CatalogIgdbPlatform(app_id=app_id, **fields)
            session.add(created)
            provenance[app_id] = created
        else:
            for name, value in fields.items():
                setattr(existing, name, value)
    if published:
        version = encoder.verified_encoder_version()
        if version is None:
            raise RuntimeError("verified_local_encoder_unavailable")
        rows = await _load_games(session, [app_id for _, app_id, _ in published])
        changed |= await embed_catalog_rows(session, rows, version)
        await session.flush()
        await ensure_public_features(session, (catalog_feature_from_game(g) for g in rows))
        await assign_catalog_identities(session, [g.app_id for g in rows])

    # Withdraw published rows IGDB has invalidated. A row the floored walk returned is judged
    # by this run's decision; one it did not return is re-read by id.
    by_igdb_id = {d.record.game_id: d for d in decisions}
    reasons: dict[int, str] = {}
    unseen: dict[int, int] = {}
    for app_id, current in own.items():
        if current.metadata_status == "withdrawn":
            continue
        igdb_id = _igdb_native_id(current.playstation_catalog_id)
        if igdb_id is None:
            continue
        judged = by_igdb_id.get(igdb_id)
        if judged is None:
            unseen[igdb_id] = app_id
        elif reason := _withdraw_reason_for(judged.resolution):
            reasons[app_id] = reason
    if unseen:
        fetched = await client.games_by_ids(sorted(unseen))
        for igdb_id, app_id in unseen.items():
            reason = _fetched_withdraw_reason(
                fetched.get(igdb_id),
                frozenset(reserved),
                name_counts,
                facts.on_steam,
                facts.registry_owned,
                steam_proven,
                playstation_ids,
            )
            if reason:
                reasons[app_id] = reason
    changed |= await _withdraw_native_rows(session, reasons, own, provenance, now=now, tally=tally)
    await session.flush()
    tally.changed = len(changed)
    return tally.result()


# ---------------------------------------------------------------------------
# The operator command
# ---------------------------------------------------------------------------


def _part_json(part: PartResult | None) -> dict[str, object] | None:
    if part is None:
        return None
    return {
        "counts": dict(part.counts),
        "examples": {k: list(v) for k, v in part.examples.items()},
        "changed": part.changed,
    }


@dataclass(frozen=True)
class PlaystationCatalogResult:
    native: PartResult | None
    flags: PartResult | None
    changed: int
    bumped: bool
    dry_run: bool

    def to_json(self) -> dict[str, object]:
        return {
            "native": _part_json(self.native),
            "flags": _part_json(self.flags),
            "changed": self.changed,
            "bumped": self.bumped,
            "dry_run": self.dry_run,
        }


async def refresh_playstation_catalog(
    sessionmaker: async_sessionmaker[AsyncSession],
    client: PlaystationIGDB,
    *,
    part: Literal["flags", "native", "all"] = "all",
    min_ratings: int = DEFAULT_MIN_RATINGS,
    refresh: bool = False,
    limit: int | None = None,
    dry_run: bool = False,
    now: datetime | None = None,
) -> PlaystationCatalogResult:
    """Run the native pass then the flag pass in one transaction.

    Native first, so a native row withdrawn as ``now_on_steam`` lets its Steam row be flagged
    in the same run. One ``bump_catalog_version`` when any catalog row changed; a dry run, or
    any error part-way, rolls everything back: no rows, no labels, no provenance, no bump."""
    now = now or datetime.now(UTC)
    async with sessionmaker() as session:
        try:
            native = flags = None
            if part in ("native", "all"):
                native = await run_native_pass(
                    session, client, now=now, min_ratings=min_ratings, limit=limit
                )
            if part in ("flags", "all"):
                flags = await run_flag_pass(session, client, now=now, refresh=refresh, limit=limit)
            changed = (native.changed if native else 0) + (flags.changed if flags else 0)
            bumped = False
            if dry_run:
                await session.rollback()
            else:
                if changed:
                    await bump_catalog_version(session)
                    bumped = True
                await session.commit()
        except BaseException:
            await session.rollback()
            raise
    return PlaystationCatalogResult(native, flags, changed, bumped, dry_run)
