"""Index the existing case-insensitive top-level catalog tag-key lookup."""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep jsonb_object_keys errors for nonobjects and SQL NULL -> empty keys.
    # Do not mark STRICT: SQL NULL historically produced no matching keys.
    op.execute("""
CREATE FUNCTION public.hyperion_catalog_tag_keys(value jsonb) RETURNS text[]
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT COALESCE(pg_catalog.array_agg(pg_catalog.lower(k)), '{}'::text[])
    FROM pg_catalog.jsonb_object_keys(value) AS k
$$
""")
    op.execute("""
CREATE INDEX ix_catalog_tag_keys_gin ON catalog_games
USING gin (public.hyperion_catalog_tag_keys(tags) array_ops)
""")


def downgrade() -> None:
    op.drop_index("ix_catalog_tag_keys_gin", table_name="catalog_games")
    op.execute("DROP FUNCTION public.hyperion_catalog_tag_keys(jsonb)")
