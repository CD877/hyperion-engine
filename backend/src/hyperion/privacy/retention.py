"""Bounded oldest-first retention under the existing account lock."""

from datetime import UTC, datetime
from typing import cast

from sqlalchemy import CursorResult, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.models import User
from hyperion.privacy.journal import check_generation

# Predicates are rechecked after locking User, preventing a new reference between
# victim discovery and deletion. No input-supplied SQL identifiers.
POLICIES = (
    (
        "psn_evidence",
        "observed_at",
        "kind='timepoint' AND observed_at < CAST(:now AS timestamptz) - interval '90 days'",
    ),
    (
        "xbox_evidence",
        "observed_at",
        "kind='timepoint' AND observed_at < CAST(:now AS timestamptz) - interval '90 days'",
    ),
    (
        "gog_evidence",
        "observed_at",
        "kind='timepoint' AND observed_at < CAST(:now AS timestamptz) - interval '90 days'",
    ),
    (
        "sync_jobs",
        "finished_at",
        """status NOT IN ('queued','running')
        AND finished_at < CAST(:now AS timestamptz) - interval '30 days'""",
    ),
    (
        "recommendation_runs",
        "created_at",
        "created_at < CAST(:now AS timestamptz) - interval '90 days'",
    ),
    (
        "activity_observations",
        "observed_at",
        """
        observed_at < CAST(:now AS timestamptz) - interval '90 days'
        AND NOT EXISTS (SELECT 1 FROM recommendation_observation_links l
                        WHERE l.observation_id=t.id)""",
    ),
    (
        "profile_snapshots",
        "created_at",
        """
        created_at < CAST(:now AS timestamptz) - interval '30 days'
        AND id <> (SELECT id FROM profile_snapshots p
            WHERE p.steam_id=t.steam_id AND p.auth_generation=t.auth_generation
            ORDER BY created_at DESC,id DESC LIMIT 1)
        AND NOT EXISTS (SELECT 1 FROM recommendation_runs r WHERE r.profile_snapshot_id=t.id)""",
    ),
    (
        "playtime_snapshots",
        "snapshot_at",
        """
        snapshot_at < CAST(:now AS timestamptz) - interval '365 days'
        AND id NOT IN (SELECT DISTINCT ON(app_id) id FROM playtime_snapshots p
            WHERE p.steam_id=t.steam_id
            ORDER BY app_id,playtime_forever DESC,snapshot_at DESC,id DESC)""",
    ),
    (
        "generation_claims",
        "created_at",
        """
        status='failed' AND created_at < CAST(:now AS timestamptz) - interval '30 days'""",
    ),
)


async def prune_expired_data(session: AsyncSession, now: datetime) -> dict[str, int]:
    if now.utcoffset() is None:
        raise ValueError("aware UTC time required")
    params = {"now": now.astimezone(UTC)}
    selections = []
    for table, clock, predicate in POLICIES:
        generation = (
            "" if table == "playtime_snapshots" else " AND t.auth_generation=u.auth_generation"
        )
        selections.append(
            f"""SELECT '{table}' AS kind,t.steam_id,u.auth_generation,
                CAST(t.id AS text) AS id,t.{clock} AS expired_at
                FROM "{table}" t JOIN users u ON u.steam_id=t.steam_id {generation}
                WHERE ({predicate.replace("created_at <", "t.created_at <")})"""
        )
    victims = (
        await session.execute(
            text(
                "SELECT * FROM ("
                + " UNION ALL ".join(selections)
                + ") victims ORDER BY expired_at,kind,id LIMIT 100"
            ),
            params,
        )
    ).all()
    predicates = {table: predicate for table, _, predicate in POLICIES}
    counts: dict[str, int] = {}
    for victim in victims:
        user = await session.scalar(
            select(User)
            .where(User.steam_id == victim.steam_id, User.auth_generation == victim.auth_generation)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if user is None:
            continue
        await check_generation(user.auth_generation)
        table = victim.kind
        result = await session.execute(
            text(
                f'DELETE FROM "{table}" t WHERE CAST(t.id AS text)=:id AND steam_id=:owner '
                f"AND ({predicates[table]})"
            ),
            {**params, "id": victim.id, "owner": user.steam_id},
        )
        counts[table] = counts.get(table, 0) + cast(CursorResult[object], result).rowcount
    return counts
