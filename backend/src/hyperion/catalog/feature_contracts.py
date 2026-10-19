"""Public catalog value/hash contracts; no SQL, encoder loading, or provider access.

Only encode make_encoder_input(...).text. Its hash covers those exact UTF-8 bytes;
encoder identity is separate. Rebuilding callers must never stamp old vectors.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

FEATURE_SCHEMA_VERSION = "catalog-feature-v1"
ENCODER_INPUT_VERSION = "name-tags-v1"


def canonical_json(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def embedding_input_hash(encoded_text: str) -> str:
    return hashlib.sha256(encoded_text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EncoderInput:
    text: str
    format_version: str = ENCODER_INPUT_VERSION

    @property
    def input_hash(self) -> str:
        return embedding_input_hash(self.text)


def make_encoder_input(name: str, tag_names: Iterable[str]) -> EncoderInput:
    """Strip outer name whitespace, sort unique exact tag names by Unicode order.

    Tag vote changes do not change encoded text; tag/name changes can. No hidden
    case-folding, frequency ordering, model dependency, or locale-dependent sort.
    """
    return EncoderInput(" ".join((name.strip(), *sorted(set(tag_names)))).strip())


@dataclass(frozen=True)
class StoreLink:
    provider: Literal["steam", "playstation"]
    url: str

    def __post_init__(self) -> None:
        parsed = urlsplit(self.url)
        hosts = {
            "steam": {"store.steampowered.com"},
            "playstation": {"www.playstation.com", "playstation.com", "store.playstation.com"},
        }
        if (
            self.provider not in hosts
            or parsed.scheme != "https"
            or parsed.hostname not in hosts[self.provider]
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            raise ValueError("Invalid provider destination")


def platform_matches(app_id: int, platforms: tuple[str, ...] | list[str], platform: str) -> bool:
    return (
        platform == "all"
        or (platform == "pc" and (app_id > 0 or "PC" in platforms))
        or (platform == "playstation" and bool(set(platforms) & {"PS4", "PS5"}))
    )


@dataclass(frozen=True)
class CatalogFeatureData:
    app_id: int
    name: str
    tags: tuple[tuple[str, int], ...]
    facets: tuple[str, ...]
    reviews: int
    positive_ratio: float | None
    hltb_main_hours: float | None
    embedding: tuple[float, ...] | None = None
    canonical_input_hash: str | None = None
    embedding_input_hash: str | None = None
    embedding_encoder_version: str | None = None
    encoder_input: EncoderInput | None = None
    schema_version: str = FEATURE_SCHEMA_VERSION
    catalog_id: str | None = None
    platforms: tuple[str, ...] = ()
    store_links: tuple[StoreLink, ...] = ()
    cover_url: str | None = None

    def __post_init__(self) -> None:
        if self.app_id == 0 or self.reviews < 0:
            raise ValueError("Public identity must be nonzero and counts nonnegative")
        if self.app_id < 0 and (
            not self.catalog_id
            or not re.fullmatch(r"playstation:[a-z0-9]+(?:-[a-z0-9]+)*", self.catalog_id)
        ):
            raise ValueError("Native identity requires explicit PlayStation namespace")
        if self.app_id > 0 and self.catalog_id not in (None, f"steam:{self.app_id}"):
            raise ValueError("Positive identity must be its real Steam app ID")
        if set(self.platforms) - {"PC", "PS4", "PS5"}:
            raise ValueError("Unsupported platform")
        if self.app_id < 0 and any(link.provider == "steam" for link in self.store_links):
            raise ValueError("Native catalog keys cannot identify Steam offers")
        if len(dict(self.tags)) != len(self.tags):
            raise ValueError("Duplicate public tag names")
        object.__setattr__(self, "tags", tuple(sorted(self.tags)))
        object.__setattr__(self, "facets", tuple(sorted(set(self.facets))))
        if self.embedding is not None and (
            len(self.embedding) != 384 or any(not math.isfinite(v) for v in self.embedding)
        ):
            raise ValueError("Embedding must contain 384 finite values or be unknown")
        # Reject nonfinite public scalars as well; JSON has no portable NaN/Infinity.
        canonical_json(self.to_payload())

    def to_payload(self) -> dict[str, object]:
        """Fresh public-only mapping matching CatalogFeature columns (excluding key/time)."""
        payload: dict[str, object] = {
            "app_id": self.app_id,
            "schema_version": self.schema_version,
            "name": self.name,
            "tags": dict(self.tags),
            "facets": list(self.facets),
            "reviews": self.reviews,
            "positive_ratio": self.positive_ratio,
            "hltb_main_hours": self.hltb_main_hours,
            "embedding": list(self.embedding) if self.embedding is not None else None,
            "canonical_input_hash": self.canonical_input_hash,
            "embedding_input_hash": self.embedding_input_hash,
            "embedding_encoder_version": self.embedding_encoder_version,
            "encoder_input": {
                "text": self.encoder_input.text,
                "format_version": self.encoder_input.format_version,
            }
            if self.encoder_input is not None
            else None,
        }
        # Preserve every historical v1 byte/hash when additive metadata is absent.
        if self.catalog_id is not None:
            payload["catalog_id"] = self.catalog_id
        if self.platforms:
            payload["platforms"] = list(self.platforms)
        if self.store_links:
            payload["store_links"] = [
                {"provider": link.provider, "url": link.url} for link in self.store_links
            ]
        if self.cover_url is not None:
            payload["cover_url"] = self.cover_url
        return payload

    @property
    def canonical_json(self) -> str:
        return canonical_json(self.to_payload())

    @property
    def feature_hash(self) -> str:
        return hashlib.sha256(self.canonical_json.encode("utf-8")).hexdigest()


def is_embedding_verified(feature: CatalogFeatureData, *, expected_encoder_version: str) -> bool:
    current = make_encoder_input(feature.name, (tag for tag, _ in feature.tags))
    return (
        feature.embedding is not None
        and bool(expected_encoder_version)
        and feature.encoder_input == current
        and feature.canonical_input_hash == current.input_hash
        and feature.embedding_input_hash == current.input_hash
        and feature.embedding_encoder_version == expected_encoder_version
    )
