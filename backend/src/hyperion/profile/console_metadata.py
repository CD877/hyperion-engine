"""The projection's read of ``console_title_metadata``.

Shared public records written by ``python -m hyperion.catalog console-metadata``: an IGDB
record accepted under the exact-key rule, with catalog-vocabulary tags traceable to named
IGDB fields. The projection only reads them (one query, no provider I/O) and uses a record
two ways: a cited Steam release joins a title to that catalog row, and the cited tags make
an otherwise tagless native source count toward taste. A record that is not ``matched`` or
``aliased`` is never used.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.console_title_metadata import ConsoleTitleMetadata

IDENTIFIED_RESOLUTIONS = frozenset({"matched", "aliased"})


@dataclass(frozen=True)
class ConsoleTitleRecord:
    platform_family: str
    title_key: str
    resolution: str
    igdb_name: str | None = None
    igdb_url: str | None = None
    igdb_game_id: int | None = None
    steam_app_ids: tuple[int, ...] = ()
    tags: tuple[str, ...] = ()

    @property
    def identified(self) -> bool:
        return self.resolution in IDENTIFIED_RESOLUTIONS

    @property
    def name(self) -> str:
        """The cited IGDB name (duck-types ``PlaystationMetadata.name``)."""
        return self.igdb_name or ""

    @property
    def source_urls(self) -> tuple[str, ...]:
        return (self.igdb_url,) if self.igdb_url else ()


ConsoleMetadataMap = Mapping[tuple[str, str], ConsoleTitleRecord]


def _ints(values: object) -> tuple[int, ...]:
    if not isinstance(values, list):
        return ()
    return tuple(v for v in values if isinstance(v, int) and not isinstance(v, bool))


def record_from_row(row: ConsoleTitleMetadata) -> ConsoleTitleRecord:
    tags = row.tags if isinstance(row.tags, list) else []
    return ConsoleTitleRecord(
        platform_family=row.platform_family,
        title_key=row.title_key,
        resolution=row.resolution,
        igdb_name=row.igdb_name,
        igdb_url=row.igdb_url,
        igdb_game_id=row.igdb_game_id,
        steam_app_ids=_ints(row.steam_app_ids),
        tags=tuple(tag for tag in tags if isinstance(tag, str)),
    )


def identified_record(
    metadata: ConsoleMetadataMap | None, platform_family: str, title_key: str
) -> ConsoleTitleRecord | None:
    """The cited record for a title, or None unless it is ``matched``/``aliased`` and names
    its IGDB game (a record is only ever used when it can be cited)."""
    if not metadata:
        return None
    record = metadata.get((platform_family, title_key))
    return record if record is not None and record.identified and record.igdb_name else None


def steam_join(record: ConsoleTitleRecord, catalog_app_ids: Collection[int]) -> int | None:
    """The record's one Steam release present in the catalog, else None. Zero or several is
    no join: choosing between two releases would be a guess. Only positive ids count, because
    negative catalog ids are PlayStation-native rows, never Steam releases."""
    present = {app for app in record.steam_app_ids if app > 0 and app in catalog_app_ids}
    return next(iter(present)) if len(present) == 1 else None


async def load_console_metadata(session: AsyncSession) -> dict[tuple[str, str], ConsoleTitleRecord]:
    """Every record, keyed by its primary key. The table is small and public."""
    rows = (await session.scalars(select(ConsoleTitleMetadata))).all()
    return {(row.platform_family, row.title_key): record_from_row(row) for row in rows}
