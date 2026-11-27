"""Add entries (who went into which space, and when)

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("space_id", sa.Integer(), nullable=False),
        sa.Column("worker_name", sa.String(100), nullable=False),
        sa.Column("entered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_check_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entered_by_id", sa.Integer(), nullable=False),
        sa.Column("exited_by_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "exited_at IS NULL OR exited_at >= entered_at",
            name=op.f("ck_entries_exit_after_entry"),
        ),
        sa.ForeignKeyConstraint(
            ["entered_by_id"], ["users.id"], name=op.f("fk_entries_entered_by_id")
        ),
        sa.ForeignKeyConstraint(
            ["exited_by_id"], ["users.id"], name=op.f("fk_entries_exited_by_id")
        ),
        sa.ForeignKeyConstraint(["space_id"], ["spaces.id"], name=op.f("fk_entries_space_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entries")),
    )
    op.create_index("ix_entries_space_id", "entries", ["space_id"])
    op.create_index(
        "uq_entries_active_worker",
        "entries",
        [sa.text("lower(worker_name)")],
        unique=True,
        postgresql_where=sa.text("exited_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("entries")
