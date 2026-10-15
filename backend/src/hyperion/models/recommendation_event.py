from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class ActivityObservation(AccountOwned, Base):
    __tablename__ = "activity_observations"
    __table_args__ = (
        account_fk("fk_observation_account"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_observation_owner_id"),
        UniqueConstraint(
            "steam_id", "auth_generation", "id", "app_id", name="uq_observation_owner_app"
        ),
        UniqueConstraint(
            "steam_id", "source_job_id", "app_id", "kind", name="uq_observation_source"
        ),
        CheckConstraint(
            "kind IN ('playtime_increased','ownership_first_seen')", name="ck_observation_kind"
        ),
        CheckConstraint("source = 'steam_sync'", name="ck_observation_source"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_job_id: Mapped[UUID] = mapped_column(Uuid)
    app_id: Mapped[int] = mapped_column(Integer, ForeignKey("catalog_games.app_id"))
    kind: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, server_default="steam_sync")
    before_value: Mapped[int] = mapped_column(BigInteger)
    after_value: Mapped[int] = mapped_column(BigInteger)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RecommendationEvent(AccountOwned, Base):
    __tablename__ = "recommendation_events"
    __table_args__ = (
        account_fk("fk_event_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "run_id", "impression_id"],
            [
                "recommendation_impressions.steam_id",
                "recommendation_impressions.auth_generation",
                "recommendation_impressions.run_id",
                "recommendation_impressions.id",
            ],
            ondelete="CASCADE",
            name="fk_event_impression",
        ),
        UniqueConstraint("steam_id", "event_id", name="uq_event_user_id"),
        CheckConstraint(
            (
                "(kind IN "
                "('impression_visible','why_opened','store_opened','dismissed') AND "
                "source = 'client_interaction') OR (kind IN "
                "('intended_play','intended_buy','intended_wishlist','started_reported','enjoyed_reported','returned_reported','bought_reported','wishlisted_reported')"
                " AND source = 'user_report')"
            ),
            name="ck_event_kind_source",
        ),
        CheckConstraint("char_length(note) <= 500", name="ck_event_note"),
        CheckConstraint(
            (
                "(kind = 'dismissed' AND scope IS NOT NULL "
                "AND scope IN ('this_run','until_tomorrow') AND "
                "(reason IS NULL OR reason IN "
                "('not_tonight','not_interested','wrong_subgenre','wrong_combat_style','too_old','already_known','already_played_elsewhere','other')))"
                " OR (kind <> 'dismissed' AND scope IS NULL AND reason IS NULL AND "
                "expires_at IS NULL)"
            ),
            name="ck_event_dismissal",
        ),
        CheckConstraint(
            "scope IS NULL OR (scope = 'this_run' AND expires_at IS NULL) OR "
            "(scope = 'until_tomorrow' AND expires_at IS NOT NULL)",
            name="ck_event_dismissal_expiry",
        ),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    run_id: Mapped[UUID] = mapped_column(Uuid)
    impression_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    payload_hash: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    scope: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RecommendationObservationLink(AccountOwned, Base):
    __tablename__ = "recommendation_observation_links"
    __table_args__ = (
        account_fk("fk_link_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "observation_id", "app_id"],
            [
                "activity_observations.steam_id",
                "activity_observations.auth_generation",
                "activity_observations.id",
                "activity_observations.app_id",
            ],
            ondelete="CASCADE",
            name="fk_link_observation",
        ),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "impression_id", "app_id"],
            [
                "recommendation_impressions.steam_id",
                "recommendation_impressions.auth_generation",
                "recommendation_impressions.id",
                "recommendation_impressions.app_id",
            ],
            ondelete="CASCADE",
            name="fk_link_impression",
        ),
    )
    observation_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    impression_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    app_id: Mapped[int] = mapped_column(Integer)
    attribution_kind: Mapped[str] = mapped_column(Text)
