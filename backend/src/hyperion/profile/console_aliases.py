"""Reviewed dashboard-name aliases for console titles IGDB cannot find by their stored name.

The Xbox 360 dashboard stores abbreviations ("TC's GRAW", "COD: Black Ops II"); an alias
names the full title the abbreviation is believed to stand for. An alias is a hypothesis,
never a decision: ``python -m hyperion.catalog console-metadata`` searches IGDB for the full
title and accepts it only under the same exact-key rule as any other title, so a wrong alias
records ``no_match`` instead of a wrong identity. No fuzzy, sequel or remake matching; every
entry must name a real title (the same note as ``_ALIASES`` in ``profile/connected.py``).

Keyed ``(platform_family, provider name as the dashboard spells it)``. Lookup ignores only
letter case, accents, symbols and punctuation (``title_key``). ``CONSOLE_ALIASES_VERSION`` is
the first twelve hex characters of the SHA-256 of the sorted entries, so editing this file
makes the command re-ask every unresolved title once.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping

from hyperion.profile.connected import title_key

_XBOX_ALIASES: tuple[tuple[str, str], ...] = (
    ("TC's GRAW", "Tom Clancy's Ghost Recon Advanced Warfighter"),
    ("COD: Black Ops II", "Call of Duty: Black Ops II"),
    ("Call of Duty: WaW", "Call of Duty: World at War"),
    ("Modern Warfare® 2", "Call of Duty: Modern Warfare 2"),
    ("DB: Raging Blast 2", "Dragon Ball: Raging Blast 2"),
    ("DBZ Budokai HD", "Dragon Ball Z: Budokai HD Collection"),
    ("U. MARVEL VS. CAPCOM 3", "Ultimate Marvel vs. Capcom 3"),
    ("MARVEL VS. CAPCOM 3", "Marvel vs. Capcom 3: Fate of Two Worlds"),
    ("SUPER STREETFIGHTER IV", "Super Street Fighter IV"),
    ("SuperStreetFighter2THD", "Super Street Fighter II Turbo HD Remix"),
    ("SF3: Online Edition", "Street Fighter III: 3rd Strike Online Edition"),
    ("KOF XIII", "The King of Fighters XIII"),
    ("TEKKEN TAG 2", "Tekken Tag Tournament 2"),
    ("BLAZBLUE CS EXTEND", "BlazBlue: Continuum Shift Extend"),
    ("GUILTY GEAR XX AC PLUS", "Guilty Gear XX Accent Core Plus"),
    ("Resident Evil: ORC", "Resident Evil: Operation Raccoon City"),
    ("DEADRISING2:CASE WEST", "Dead Rising 2: Case West"),
    ("DMC HD Collection", "Devil May Cry HD Collection"),
    ("Transformers: WFC", "Transformers: War for Cybertron"),
    ("TRANSFORMERS: FoC", "Transformers: Fall of Cybertron"),
    ("Transformers 2", "Transformers: Revenge of the Fallen"),
    ("XMen Origins Wolverine", "X-Men Origins: Wolverine"),
    ("PGR 4", "Project Gotham Racing 4"),
    ("PES 2009", "Pro Evolution Soccer 2009"),
    ("GTA IV", "Grand Theft Auto IV"),
    ("The Force Unleashed", "Star Wars: The Force Unleashed"),
    ("Halo: CE Anniversary", "Halo: Combat Evolved Anniversary"),
    ("PAC-MAN CE DX", "Pac-Man Championship Edition DX"),
    ("Sonic 4 Episode I", "Sonic the Hedgehog 4: Episode I"),
    ("Star Trek Legacy", "Star Trek: Legacy"),
    ("Yu-Gi-Oh! 5D's", "Yu-Gi-Oh! 5D's Decade Duels"),
    ("NBA STREET Homecourt", "NBA Street Homecourt"),
    ("Gears of War: Ultimate Edition for Windows 10", "Gears of War: Ultimate Edition"),
)

CONSOLE_ALIASES: Mapping[tuple[str, str], str] = {
    ("xbox", name): title for name, title in _XBOX_ALIASES
}


def aliases_version(aliases: Mapping[tuple[str, str], str]) -> str:
    lines = sorted(f"{family}\t{name}\t{title}" for (family, name), title in aliases.items())
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:12]


CONSOLE_ALIASES_VERSION: str = aliases_version(CONSOLE_ALIASES)

_INDEX: Mapping[tuple[str, str], str] = {
    (family, title_key(name)): title for (family, name), title in CONSOLE_ALIASES.items()
}


def alias_for(platform_family: str, provider_name: str) -> str | None:
    """The reviewed full title for a dashboard abbreviation, or None. A hypothesis for the
    command to verify against IGDB, never an identity."""
    return _INDEX.get((platform_family, title_key(provider_name)))
