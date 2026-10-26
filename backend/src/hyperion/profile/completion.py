"""Completion unlocks: a cited achievement or trophy whose own text says the game was finished.

This is not a statistical proxy. Nothing here is inferred from playtime, inactivity, HLTB
length or unlock ratios. A game is treated as finished only when one of these holds, and
the signal always cites the record that establishes it:

* ``completion_unlock``: an unlocked achievement or earned trophy whose provider text says
  the game, story or campaign was completed ("Complete the game", "Finish the main story",
  "View the final credits", "Completed all Acts of the Campaign"). Numbered chapters or
  missions, prologues, tutorials, side content, versus modes and single matches never
  qualify; a negative anywhere in the text rejects the record.
* ``platinum``: the PlayStation platinum trophy is earned.
* ``all_unlocks``: every defined achievement is unlocked. Sets smaller than
  ``MIN_FULL_SET`` are ignored because a tiny set proves little.

The text rule is deliberately conservative: a missed completion costs one suggestion the
player can decline, a false completion hides a game they never finished. Reported state
outranks every signal; see ``recommender.policy.eligibility``.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.evidence import CompletionBasis, CompletionPlatform, CompletionSignal
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.profile.connected import ConnectedHistory, ConnectedProjection
from hyperion.profile.playstation_trophies import TrophyTitleClassification
from hyperion.profile.xbox_history import XBOX_KEY_PREFIX

MIN_FULL_SET = 5

_VERB = (
    r"(?:complet\w*|finish\w*|beat(?:en)?|clear\w*|conquer\w*|defeat\w*|kill\w*|destroy\w*|"
    r"vanquish\w*|slay|slain|slew)"
)
_QUALIFIER = (
    r"(?:(?:the|this|your|its)\s+)?"
    r"(?:(?:main|single[- ]player|solo|entire|whole|full|primary|principal)\s+)?"
)
_UNIT = r"(?:chapter|mission|level|boss|episode|act|stage|battle|quest|case|world|fight|encounter)"
_OBJECT = (
    r"(?:game|story(?:line)?|campaign|plot|adventure|journey|narrative|saga|"
    r"main\s+quest(?:\s*line)?|"
    rf"(?:final|last|ultimate|closing)\s+{_UNIT}|"
    r"all\s+(?:(?:the|\d+)\s+)?(?:story\s+)?"
    r"(?:acts|chapters|missions|levels|episodes|stages|worlds|cases|quests)"
    r"(?:\s+(?:of|in)\s+(?:the\s+)?(?:campaign|story|game|main\s+story))?|"
    r"every\s+(?:story\s+)?(?:act|chapter|mission|level|episode|stage|world|case))"
)
_FINISH = re.compile(rf"\b{_VERB}\s+{_QUALIFIER}{_OBJECT}\b")
# End credits only: "credits" is also an in-game currency ("Acquire 1000 credits").
_CREDITS = re.compile(
    r"\b(?:end|ending|final|closing|game)\s+credits\b|\bcredits\s+roll\w*\b|"
    r"\b(?:watch|view|see|saw|seen|sit\s+through|roll|reach)\w*\s+(?:the\s+)?"
    r"(?:end\s+|final\s+|closing\s+)?credits\b"
)
_ENDING = re.compile(
    r"\b(?:reach\w*|see|saw|seen|unlock\w*|witness\w*|get|got|achiev\w*|experienc\w*|"
    r"obtain\w*|view\w*|discover\w*|find|found|earn\w*|watch\w*)\s+"
    r"(?:(?:the|an|any|one|every|all|each|a|your)\s+)?(?:\w+\s+){0,2}endings?\b"
)
_END_OF = re.compile(r"\bend\s+of\s+the\s+(?:game|story|campaign|journey|road|adventure)\b")
_POSITIVE = (_FINISH, _CREDITS, _ENDING, _END_OF)
_NEGATIVE = re.compile(
    r"\b(?:prologue|tutorial|intro|introduction|opening|demo|side|optional|bonus|secondary|"
    r"daily|weekly|versus|ranked|arena|endless|training|practice|time\s+trial|"
    r"trial\s+(?:mode|version)|dlc|expansion|match(?:es)?|round|race|lap)\b|"
    r"\bnew\s+game\s*\+|\bng\+|"
    r"\b(?:first|1st|initial)\s+"
    r"(?:chapter|mission|level|act|stage|episode|world|area|quest|boss|case|part|day|night)\b|"
    r"\b(?:chapter|mission|level|act|stage|episode|world|case|day|night|week|wave|zone|area|"
    r"sector|floor|district|region|part)\s+"
    r"(?:\d+|[ivx]+|one|two|three|four|five|six|seven|eight|nine|ten)\b|"
    r"\b(?:a|an|any|one|single|\d+)\s+(?:story\s+)?"
    r"(?:chapter|mission|level|quest|stage|game|games|story|stories|boss|bosses)\b|"
    # A unit right after the object is a part of it ("Story Mode chapter"), unless the
    # phrase is "all/every story chapters"; a quoted or bracketed name is one chapter.
    r"\b(?<!all )(?<!every )(?:story|campaign|game)\s+(?:mode\s+)?"
    r"(?:chapter|mission|level|episode|stage|act|quest)s?\b|"
    r"\b(?:chapter|mission|level|episode|stage|act)\s+[\"“'(]|"
    # A share of the story is not the story ("Complete Story Mode 50%").
    r"\b\d{1,2}(?:\.\d+)?\s*%|\bhalf(?:way)?\b"
)

_BASIS_ORDER: dict[CompletionBasis, int] = {"completion_unlock": 0, "platinum": 1, "all_unlocks": 2}
_PLATFORM_ORDER: dict[CompletionPlatform, int] = {"steam": 0, "playstation": 1, "xbox": 2}


def completion_text_matches(name: str | None, description: str | None) -> bool:
    """True when the record's own text says the game, story or campaign was finished."""
    text = " ".join(part.strip() for part in (name, description) if part and part.strip())
    if not text:
        return False
    folded = text.casefold()
    if _NEGATIVE.search(folded):
        return False
    return any(pattern.search(folded) for pattern in _POSITIVE)


@dataclass(frozen=True)
class UnlockText:
    """One unlocked achievement or earned trophy with the provider's own text."""

    source_key: str
    name: str | None
    description: str | None
    unlocked_at: datetime | None
    kind: str | None = None  # PlayStation trophy type; "platinum" closes the set.


def _time(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.utcoffset() is not None else None
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp.astimezone(UTC) if stamp.utcoffset() is not None else None


def _count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _ordered(unlocks: Iterable[UnlockText]) -> list[UnlockText]:
    # The earliest cited unlock dates the completion; undated records come last.
    return sorted(unlocks, key=lambda u: (u.unlocked_at is None, u.unlocked_at or datetime.min))


def completion_from_unlocks(
    platform: CompletionPlatform,
    source_key: str,
    unlocks: Sequence[UnlockText],
    *,
    defined: int | None,
    unlocked: int | None,
    last_unlock: datetime | None = None,
) -> CompletionSignal | None:
    """Pick the one record that establishes completion, or None.

    Precedence: a completion unlock (its text says finished) over the platinum trophy over a
    complete unlock set. Each is a provider record; none is a statistical inference.
    """
    ordered = _ordered(unlocks)
    for unlock in ordered:
        if completion_text_matches(unlock.name, unlock.description):
            return CompletionSignal(
                platform,
                "completion_unlock",
                unlock.source_key,
                unlock.unlocked_at,
                name=unlock.name,
                description=unlock.description,
            )
    for unlock in ordered:
        if unlock.kind == "platinum":
            return CompletionSignal(
                platform,
                "platinum",
                unlock.source_key,
                unlock.unlocked_at,
                name=unlock.name,
                description=unlock.description,
            )
    if defined is not None and unlocked is not None and unlocked == defined >= MIN_FULL_SET:
        dates = [u.unlocked_at for u in ordered if u.unlocked_at is not None]
        return CompletionSignal(
            platform,
            "all_unlocks",
            source_key,
            max(dates) if dates else last_unlock,
            unlocked_count=unlocked,
            total_count=defined,
        )
    return None


def steam_completion(
    app_id: int, rows: Sequence[PlayerUnlock], *, defined: int | None = None
) -> CompletionSignal | None:
    """Steam rows carry provider text only once a post-0021 sync observed it (NULL = unknown).

    ``defined`` is the full row count for the app, achieved or not. It defaults to the rows
    given, so a caller passing only achieved rows must supply it.
    """
    achieved = [r for r in rows if r.achieved]
    unlocks = [
        UnlockText(r.api_name, _text(r.name), _text(r.description), _time(r.unlock_time))
        for r in achieved
    ]
    total = defined if defined is not None else len(rows)
    return completion_from_unlocks(
        "steam", str(app_id), unlocks, defined=total, unlocked=len(achieved)
    )


def playstation_completion(
    title_key: str, definitions: Sequence[PsnEvidence], earnings: Sequence[PsnEvidence]
) -> CompletionSignal | None:
    """Earned trophies take their text from the definition row with the same trophyId."""
    by_id: dict[object, PsnEvidence] = {d.data.get("trophyId"): d for d in definitions}
    unlocks = []
    for earning in earnings:
        if earning.data.get("earned") is not True:
            continue
        definition = by_id.get(earning.data.get("trophyId"))
        detail = definition.data if definition is not None else {}
        kind = earning.data.get("trophyType") or detail.get("trophyType")
        unlocks.append(
            UnlockText(
                earning.source_key,
                _text(detail.get("trophyName")),
                _text(detail.get("trophyDetail")),
                _time(earning.data.get("earnedDateTime")),
                _text(kind),
            )
        )
    # The platinum closes the set by definition; it is not one of the unlocks it counts.
    countable = [d for d in definitions if d.data.get("trophyType") != "platinum"]
    earned = [u for u in unlocks if u.kind != "platinum"]
    return completion_from_unlocks(
        "playstation",
        title_key,
        unlocks,
        defined=len(countable) or None,
        unlocked=len(earned),
    )


def xbox_completion(
    title_id: str, achievements: Sequence[XboxEvidence], titles: Sequence[XboxEvidence]
) -> CompletionSignal | None:
    """Unlocked achievements carry their text; title rows carry the set's counts.

    Several identities may hold the same title; the identity with the most earned
    achievements supplies the counts. Full gamerscore stands in for a missing total.
    """
    unlocks = [
        UnlockText(
            a.source_key,
            _text(a.data.get("name")),
            _text(a.data.get("description")),
            _time(a.data.get("time_unlocked")),
        )
        for a in achievements
        if a.data.get("unlocked") is True
    ]
    best: tuple[int, int, datetime | None] | None = None
    for title in titles:
        earned = _count(title.data.get("earned_achievements"))
        total = _count(title.data.get("total_achievements"))
        score = _count(title.data.get("current_gamerscore"))
        maximum = _count(title.data.get("max_gamerscore"))
        if total is None and earned and score is not None and maximum and score == maximum:
            total = earned  # Every point earned: the set is complete even without its size.
        if earned is None or total is None:
            continue
        if best is None or earned > best[1]:
            best = (total, earned, _time(title.data.get("last_unlock")))
    defined, unlocked, last = best if best is not None else (None, None, None)
    return completion_from_unlocks(
        "xbox", title_id, unlocks, defined=defined, unlocked=unlocked, last_unlock=last
    )


def completions_by_app(
    history: ConnectedHistory,
    trophies: TrophyTitleClassification,
    *,
    steam: Mapping[int, CompletionSignal],
    playstation: Mapping[str, CompletionSignal],
    xbox: Mapping[str, CompletionSignal],
) -> dict[int, tuple[CompletionSignal, ...]]:
    """Attach platform signals to catalog games through the history's own joins.

    PlayStation trophy sets reach a game via the trophy-title links the connected history
    already made (``represented`` and ``trophy-title:`` keys); Xbox titles via their
    ``xbox:<title id>`` key. Native titles that never joined the catalog carry no app and
    are dropped here: they are not candidates.
    """
    key_to_app = {key: game.app_id for game in history.games for key in game.source_keys}
    found: dict[int, list[CompletionSignal]] = defaultdict(list)
    for app_id, signal in steam.items():
        found[app_id].append(signal)
    for title_key, signal in playstation.items():
        keys = [key for key, _ in trophies.represented.get(title_key, ())]
        keys.append("trophy-title:" + title_key)
        for app_id in sorted({key_to_app[k] for k in keys if k in key_to_app}):
            found[app_id].append(signal)
    for title_id, signal in xbox.items():
        xbox_app = key_to_app.get(XBOX_KEY_PREFIX + title_id)
        if xbox_app is not None:
            found[xbox_app].append(signal)
    return {
        app_id: tuple(
            sorted(
                dict.fromkeys(signals),
                key=lambda s: (_BASIS_ORDER[s.basis], _PLATFORM_ORDER[s.platform], s.source_key),
            )
        )
        for app_id, signals in sorted(found.items())
    }


@dataclass(frozen=True)
class PlatformCompletions:
    """Per-platform signals keyed by the platform's own record key, before any catalog join."""

    steam: Mapping[int, CompletionSignal] = field(default_factory=dict)
    playstation: Mapping[str, CompletionSignal] = field(default_factory=dict)
    xbox: Mapping[str, CompletionSignal] = field(default_factory=dict)
    playstation_titles: Mapping[str, str] = field(default_factory=dict)
    xbox_titles: Mapping[str, str] = field(default_factory=dict)
    # Achieved Steam rows, and how many of them already carry provider text (0021 sync).
    steam_unlocked_rows: int = 0
    steam_text_rows: int = 0


def platform_completions(
    steam_unlocked: Sequence[PlayerUnlock],
    steam_totals: Mapping[str, int],
    psn_rows: Sequence[PsnEvidence],
    xbox_rows: Sequence[XboxEvidence],
) -> PlatformCompletions:
    """Pure projection of already-fenced rows; the loader below only fetches them.

    ``steam_unlocked`` holds achieved Steam rows and ``steam_totals`` the full row count per
    app key. ``psn_rows`` are definition/earning/title rows; ``xbox_rows`` are title rows
    and achievements, of which only unlocked ones count.
    """
    by_app: dict[str, list[PlayerUnlock]] = defaultdict(list)
    for unlock_row in steam_unlocked:
        by_app[unlock_row.source_game_key].append(unlock_row)
    steam: dict[int, CompletionSignal] = {}
    for key, rows in by_app.items():
        if not key.isdigit():
            continue
        signal = steam_completion(int(key), rows, defined=steam_totals.get(key))
        if signal is not None:
            steam[int(key)] = signal

    definitions: dict[str, list[PsnEvidence]] = defaultdict(list)
    earnings: dict[str, list[PsnEvidence]] = defaultdict(list)
    psn_titles: dict[str, str] = {}
    for psn_row in psn_rows:
        if psn_row.kind == "title":
            psn_name = _text(psn_row.data.get("trophyTitleName"))
            if psn_name:
                psn_titles[psn_row.source_key] = psn_name
            continue
        if psn_row.kind not in ("definition", "earning"):
            continue
        title_key = psn_row.data.get("title_key")
        if not isinstance(title_key, str):
            continue
        (definitions if psn_row.kind == "definition" else earnings)[title_key].append(psn_row)
    playstation: dict[str, CompletionSignal] = {}
    for title_key, earned in earnings.items():
        signal = playstation_completion(title_key, definitions.get(title_key, ()), earned)
        if signal is not None:
            playstation[title_key] = signal

    xbox_title_rows: dict[str, list[XboxEvidence]] = defaultdict(list)
    xbox_unlocks: dict[str, list[XboxEvidence]] = defaultdict(list)
    xbox_titles: dict[str, str] = {}
    for xbox_row in xbox_rows:
        if xbox_row.kind == "title":
            xbox_title_rows[xbox_row.source_key].append(xbox_row)
            xbox_name = _text(xbox_row.data.get("name"))
            if xbox_name:
                xbox_titles.setdefault(xbox_row.source_key, xbox_name)
            continue
        if xbox_row.kind != "achievement" or xbox_row.data.get("unlocked") is not True:
            continue
        title_id = xbox_row.data.get("title_id") or xbox_row.source_key.partition(":")[0]
        if isinstance(title_id, str):
            xbox_unlocks[title_id].append(xbox_row)
    xbox: dict[str, CompletionSignal] = {}
    for title_id in sorted(set(xbox_title_rows) | set(xbox_unlocks)):
        signal = xbox_completion(
            title_id, xbox_unlocks.get(title_id, ()), xbox_title_rows.get(title_id, ())
        )
        if signal is not None:
            xbox[title_id] = signal

    return PlatformCompletions(
        steam,
        playstation,
        xbox,
        psn_titles,
        xbox_titles,
        len(steam_unlocked),
        sum(1 for r in steam_unlocked if _text(r.name) or _text(r.description)),
    )


async def load_platform_completions(
    session: AsyncSession, steam_id: int, generation: UUID
) -> PlatformCompletions:
    """Account-fenced read of every platform's unlock records for the current incarnation."""
    steam_rows = (
        await session.scalars(
            select(PlayerUnlock).where(
                PlayerUnlock.steam_id == steam_id,
                PlayerUnlock.source == "steam",
                PlayerUnlock.achieved.is_(True),
            )
        )
    ).all()
    totals = {
        key: int(count)
        for key, count in (
            await session.execute(
                select(PlayerUnlock.source_game_key, func.count())
                .where(PlayerUnlock.steam_id == steam_id, PlayerUnlock.source == "steam")
                .group_by(PlayerUnlock.source_game_key)
            )
        ).all()
    }
    psn_rows = (
        await session.scalars(
            select(PsnEvidence)
            .join(PsnConnection, PsnConnection.id == PsnEvidence.connection_id)
            .where(
                PsnEvidence.steam_id == steam_id,
                PsnEvidence.auth_generation == generation,
                PsnConnection.steam_id == steam_id,
                PsnConnection.auth_generation == generation,
                PsnEvidence.kind.in_(("definition", "earning", "title")),
            )
        )
    ).all()
    xbox_rows = (
        await session.scalars(
            select(XboxEvidence)
            .join(XboxConnection, XboxConnection.id == XboxEvidence.connection_id)
            .where(
                XboxEvidence.steam_id == steam_id,
                XboxEvidence.auth_generation == generation,
                XboxConnection.steam_id == steam_id,
                XboxConnection.auth_generation == generation,
                (XboxEvidence.kind == "title")
                | (
                    (XboxEvidence.kind == "achievement")
                    & (XboxEvidence.data["unlocked"].astext == "true")
                ),
            )
        )
    ).all()
    return platform_completions(steam_rows, totals, psn_rows, xbox_rows)


async def load_completions(
    session: AsyncSession, steam_id: int, generation: UUID, projection: ConnectedProjection
) -> dict[int, tuple[CompletionSignal, ...]]:
    """Catalog-keyed completion signals for ranking inputs."""
    platforms = await load_platform_completions(session, steam_id, generation)
    return completions_by_app(
        projection.history,
        projection.trophies,
        steam=platforms.steam,
        playstation=platforms.playstation,
        xbox=platforms.xbox,
    )
