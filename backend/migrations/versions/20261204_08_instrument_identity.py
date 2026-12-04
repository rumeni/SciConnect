"""Protect named instrument identities without deleting existing inventory."""
import sqlalchemy as sa
from alembic import op

revision = "20261204_08"
down_revision = "20261204_07"
branch_labels = None
depends_on = None

PREDICATE = (
    "trim(coalesce(manufacturer, '') || coalesce(model, '') "
    "|| coalesce(display_name, '')) <> ''"
)
KEYS = [
    "institution_id", "instrument_type_id",
    "lower(trim(coalesce(manufacturer, '')))",
    "lower(trim(coalesce(model, '')))",
    "lower(trim(coalesce(display_name, '')))",
]


def upgrade():
    connection = op.get_bind()
    duplicates = connection.execute(sa.text(
        "SELECT " + ", ".join(KEYS) + ", count(*) FROM institution_instruments "
        "WHERE " + PREDICATE + " GROUP BY " + ", ".join(KEYS) + " HAVING count(*) > 1"
    )).fetchall()
    if duplicates:
        raise RuntimeError(
            "Duplicate instrument identities exist; give each physical unit a unique "
            "display name before migrating. No inventory was deleted."
        )
    op.create_index(
        "uq_instrument_identity", "institution_instruments",
        [sa.text(key) for key in KEYS], unique=True,
        postgresql_where=sa.text(PREDICATE), sqlite_where=sa.text(PREDICATE),
    )


def downgrade():
    op.drop_index("uq_instrument_identity", table_name="institution_instruments")
