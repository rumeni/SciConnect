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
TABLE = "institution_instruments"


def upgrade():
    connection = op.get_bind()
    duplicates = connection.execute(sa.text(
        "SELECT " + ", ".join(KEYS) + ", count(*) FROM institution_instruments "
        "WHERE " + PREDICATE + " GROUP BY " + ", ".join(KEYS) + " HAVING count(*) > 1"
    )).fetchall()
    if duplicates:
        raise RuntimeError(
            "Duplicate instrument identities exist; give each physical unit a unique "
            "display name before migrating. No inventory was deleted. "
            f"Conflicting identity groups: {duplicates[:20]!r}"
        )
    op.add_column(TABLE, sa.Column(
        "identity_manufacturer", sa.String(160),
        sa.Computed(KEYS[2], persisted=True),
    ))
    op.add_column(TABLE, sa.Column(
        "identity_model", sa.String(160),
        sa.Computed(KEYS[3], persisted=True),
    ))
    op.add_column(TABLE, sa.Column(
        "identity_name", sa.String(200),
        sa.Computed(
            "CASE WHEN trim(coalesce(manufacturer, '') || coalesce(model, '') "
            "|| coalesce(display_name, '')) = '' THEN NULL "
            "ELSE lower(trim(coalesce(display_name, ''))) END",
            persisted=True,
        ),
    ))
    op.create_unique_constraint(
        "uq_instrument_identity", TABLE,
        ["institution_id", "instrument_type_id", "identity_manufacturer",
         "identity_model", "identity_name"],
    )


def downgrade():
    op.drop_constraint("uq_instrument_identity", TABLE, type_="unique")
    for column in ("identity_name", "identity_model", "identity_manufacturer"):
        op.drop_column(TABLE, column)
