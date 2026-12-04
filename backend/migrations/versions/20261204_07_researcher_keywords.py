"""Add researcher keywords.

Revision ID: 20261204_07
Revises: 20261202_06
"""
import sqlalchemy as sa
from alembic import op

revision = "20261204_07"
down_revision = "20261202_06"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "researchers", sa.Column("keywords", sa.JSON(), nullable=False, server_default="[]")
    )


    op.create_table(
        "instrument_catalog_entries",
        sa.Column("manufacturer", sa.String(160), primary_key=True),
        sa.Column(
            "instrument_type_id", sa.Integer(),
            sa.ForeignKey("instrument_types.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column("model", sa.String(160), primary_key=True),
    )
    op.execute(sa.text("""
        INSERT INTO instrument_catalog_entries (manufacturer, instrument_type_id, model)
        SELECT MIN(trim(COALESCE(manufacturer, ''))), instrument_type_id,
               MIN(trim(COALESCE(model, '')))
        FROM institution_instruments WHERE manufacturer IS NOT NULL OR model IS NOT NULL
        GROUP BY instrument_type_id, lower(trim(COALESCE(manufacturer, ''))),
                 lower(trim(COALESCE(model, '')))
    """))


def downgrade():
    op.drop_table("instrument_catalog_entries")
    op.drop_column("researchers", "keywords")
