"""Stable legacy wire enums; canonical classification lives in evidence_rules."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

SourceMode = Literal["similar", "playstyle", "mood", "mixed"]


class Verdict(StrEnum):
    PLAY_NEXT = "PLAY_NEXT"
    BUY_OR_WISHLIST = "BUY_OR_WISHLIST"
    WAIT_FOR_SALE = "WAIT_FOR_SALE"
    LIKELY_BOUNCE = "LIKELY_BOUNCE"
    ALREADY_PLAYED_RISK = "ALREADY_PLAYED_RISK"


class Confidence(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
