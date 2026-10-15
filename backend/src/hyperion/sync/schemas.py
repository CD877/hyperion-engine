from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class ClaimedJob:
    job_id: UUID
    steam_id: int
    auth_generation: UUID
    lease_token: UUID
    snapshot_at: datetime
