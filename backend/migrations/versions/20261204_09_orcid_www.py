"""Normalize all supported ORCID URL forms, including previously migrated databases."""
import re

import sqlalchemy as sa
from alembic import op

revision = "20261204_09"
down_revision = "20261204_08"
branch_labels = None
depends_on = None


def upgrade():
    db = op.get_bind()
    seen = {}
    changes = []
    for row in db.execute(sa.text("SELECT id, orcid FROM researchers ORDER BY id")):
        if not row.orcid:
            continue
        match = re.fullmatch(
            r"(?:(?:https?://)?(?:www\.)?orcid\.org/)?"
            r"([0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9Xx])/?",
            row.orcid.strip(), re.IGNORECASE,
        )
        if not match:
            continue
        normalized = match.group(1).upper()
        if normalized in seen:
            raise RuntimeError(
                "Duplicate ORCID identities: resolve researcher IDs "
                f"{seen[normalized]} and {row.id} before migration."
            )
        seen[normalized] = row.id
        if normalized != row.orcid:
            changes.append({"id": row.id, "orcid": normalized})
    if changes:
        db.execute(sa.text("UPDATE researchers SET orcid = :orcid WHERE id = :id"), changes)


def downgrade():
    # Canonicalization is intentionally irreversible, like revision 07.
    pass
