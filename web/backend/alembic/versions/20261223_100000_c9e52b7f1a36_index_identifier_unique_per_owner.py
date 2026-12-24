"""make index identifiers unique per owner instead of across all users

Revision ID: c9e52b7f1a36
Revises: b8d41f6a2e75
Create Date: 2026-12-23 10:00:00

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "c9e52b7f1a36"
down_revision = "b8d41f6a2e75"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Loosens a constraint, so no existing row can violate the new one.
    op.drop_index("ix_indices_identifier", table_name="indices")
    op.create_index("ix_indices_identifier", "indices", ["identifier"], unique=False)
    op.create_unique_constraint(
        "uq_indices_owner_identifier", "indices", ["owner_id", "identifier"]
    )


def downgrade() -> None:
    # Fails if two owners have since used the same identifier, rather than
    # choosing whose index to rename.
    op.drop_constraint("uq_indices_owner_identifier", "indices", type_="unique")
    op.drop_index("ix_indices_identifier", table_name="indices")
    op.create_index("ix_indices_identifier", "indices", ["identifier"], unique=True)
