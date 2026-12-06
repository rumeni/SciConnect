"""Add relationship generations for atomic conditional undo.

Legacy relationships are retained unchanged; only new ORM writes get a token.
"""
import sqlalchemy as sa
from alembic import op

revision = "20261205_10"
down_revision = "20261204_09"
branch_labels = None
depends_on = None

TABLES = (
    "institution_analysis_instruments",
    "institution_analysis_targets",
    "institution_analysis_researchers",
)


def upgrade():
    for table in TABLES:
        op.add_column(table, sa.Column("generation", sa.String(32), nullable=True))


def downgrade():
    for table in reversed(TABLES):
        op.drop_column(table, "generation")
