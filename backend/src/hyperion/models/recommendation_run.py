from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class RecommendationRun(AccountOwned, Base):
    __tablename__ = "recommendation_runs"
    __table_args__ = (
        account_fk("fk_run_account"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_run_owner_id"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "profile_snapshot_id"],
            [
                "profile_snapshots.steam_id",
                "profile_snapshots.auth_generation",
                "profile_snapshots.id",
            ],
            name="fk_run_profile",
        ),
        CheckConstraint("mode IN ('similar','playstyle','mood')", name="ck_run_mode"),
        CheckConstraint("scope IN ('library','discovery','either')", name="ck_run_scope"),
        Index("ix_run_owner_created", "steam_id", "auth_generation", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    profile_snapshot_id: Mapped[UUID] = mapped_column(Uuid)
    mode: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text, server_default="library")
    context: Mapped[dict[str, object]] = mapped_column(JSONB)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cache_key: Mapped[str] = mapped_column(Text)
    versions: Mapped[dict[str, object]] = mapped_column(JSONB)
    policy_version: Mapped[str] = mapped_column(Text)
    sampling_seed: Mapped[str] = mapped_column(Text)
    force_refresh: Mapped[bool] = mapped_column(Boolean)
    content: Mapped[dict[str, object]] = mapped_column(JSONB)


class RecommendationRequest(AccountOwned, Base):
    __tablename__ = "recommendation_requests"
    __table_args__ = (
        account_fk("fk_run_request_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "run_id"],
            [
                "recommendation_runs.steam_id",
                "recommendation_runs.auth_generation",
                "recommendation_runs.id",
            ],
            ondelete="CASCADE",
            name="fk_request_run",
        ),
        Index("ix_run_current", "steam_id", "auth_generation", "last_requested_at"),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    run_id: Mapped[UUID] = mapped_column(Uuid)
    payload_hash: Mapped[str] = mapped_column(Text)
    last_requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RecommendationImpression(AccountOwned, Base):
    __tablename__ = "recommendation_impressions"
    __table_args__ = (
        account_fk("fk_impression_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "run_id"],
            [
                "recommendation_runs.steam_id",
                "recommendation_runs.auth_generation",
                "recommendation_runs.id",
            ],
            ondelete="CASCADE",
            name="fk_impression_run",
        ),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_impression_owner_id"),
        UniqueConstraint(
            "steam_id", "auth_generation", "run_id", "id", name="uq_impression_owner_run"
        ),
        UniqueConstraint(
            "steam_id", "auth_generation", "id", "app_id", name="uq_impression_owner_app"
        ),
        UniqueConstraint("run_id", "position", name="uq_impression_position"),
        UniqueConstraint("run_id", "app_id", name="uq_impression_app"),
        CheckConstraint("position BETWEEN 1 AND 24", name="ck_impression_position"),
        CheckConstraint(
            "ownership IN ('owned','unowned','unknown')", name="ck_impression_ownership"
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid)
    app_id: Mapped[int] = mapped_column(Integer, ForeignKey("catalog_games.app_id"))
    position: Mapped[int] = mapped_column(Integer)
    ownership: Mapped[str] = mapped_column(Text)
    shown_reason: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str | None] = mapped_column(Text)
    content: Mapped[dict[str, object]] = mapped_column(JSONB)


class RecommendationCandidateFeature(AccountOwned, Base):
    """Bounded private trace plus immutable public feature reference; no vector copy."""

    __tablename__ = "recommendation_candidate_features"
    __table_args__ = (
        account_fk("fk_candidate_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "run_id"],
            [
                "recommendation_runs.steam_id",
                "recommendation_runs.auth_generation",
                "recommendation_runs.id",
            ],
            ondelete="CASCADE",
            name="fk_candidate_run",
        ),
        ForeignKeyConstraint(
            ["feature_hash", "app_id"],
            ["catalog_features.feature_hash", "catalog_features.app_id"],
            ondelete="RESTRICT",
            name="fk_candidate_feature",
        ),
        UniqueConstraint("run_id", "position", name="uq_candidate_position"),
        CheckConstraint("position BETWEEN 1 AND 300", name="ck_candidate_position"),
        Index("ix_candidate_feature", "feature_hash"),
    )
    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    app_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feature_hash: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    trace: Mapped[dict[str, object]] = mapped_column(JSONB)


class GenerationClaim(AccountOwned, Base):
    __tablename__ = "generation_claims"
    __table_args__ = (
        account_fk("fk_claim_account"),
        UniqueConstraint(
            "steam_id", "auth_generation", "normalized_key", name="uq_claim_generation_key"
        ),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "run_id"],
            [
                "recommendation_runs.steam_id",
                "recommendation_runs.auth_generation",
                "recommendation_runs.id",
            ],
            ondelete="CASCADE",
            name="fk_claim_run",
        ),
        CheckConstraint("status IN ('running','succeeded','failed')", name="ck_claim_status"),
        CheckConstraint("attempt_count > 0", name="ck_claim_attempts"),
        CheckConstraint("(status = 'succeeded') = (run_id IS NOT NULL)", name="ck_claim_result"),
        Index("ix_claim_expiry", "status", "lease_until"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    normalized_key: Mapped[str] = mapped_column(Text)
    lease_token: Mapped[UUID] = mapped_column(Uuid)
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="1")
    status: Mapped[str] = mapped_column(Text, server_default="running")
    run_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
