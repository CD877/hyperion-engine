"""Wire contract for Hyperion catalog identities (resolver and live run metadata).

Every identifier is a prefixed lowercase UUID. Provider references are typed:
a Hyperion catalog alias is an internal key and can never pass as a Sony ID.
No store URL is ever derived from these values.
"""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

UUID_PATTERN = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
GAME_ID_PATTERN = f"^hyp_g_{UUID_PATTERN}$"
RELEASE_ID_PATTERN = f"^hyp_r_{UUID_PATTERN}$"
SOURCE_ID_PATTERN = f"^hyp_s_{UUID_PATTERN}$"
REFERENCE_PATTERNS = {
    ("steam", "app_id"): r"[1-9][0-9]{0,9}",
    ("playstation", "hyperion_catalog_alias"): r"playstation:[a-z0-9]+(?:-[a-z0-9]+)*",
    ("playstation", "product_id"): r"[A-Z]{2}[0-9]{4}-(?:CUSA|PPSA)[0-9]{5}_[0-9]{2}-[A-Z0-9]{16}",
}
Platform = Literal["PC", "PS4", "PS5"]


class IdentityContract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProviderReferenceOut(IdentityContract):
    provider: Literal["steam", "playstation"]
    namespace: Literal["app_id", "hyperion_catalog_alias", "product_id"]
    external_id: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def typed_reference(self) -> Self:
        pattern = REFERENCE_PATTERNS.get((self.provider, self.namespace))
        if pattern is None or not re.fullmatch(pattern, self.external_id):
            raise ValueError("invalid provider reference")
        return self


class ReleaseIdentityOut(IdentityContract):
    hyperion_release_id: str = Field(pattern=RELEASE_ID_PATTERN)
    name: str = Field(min_length=1)
    platforms: list[Platform] = Field(min_length=1)
    provider_references: list[ProviderReferenceOut]


class CatalogIdentityOut(IdentityContract):
    hyperion_game_id: str = Field(pattern=GAME_ID_PATTERN)
    releases: list[ReleaseIdentityOut]
    legacy_app_ids: list[int]
