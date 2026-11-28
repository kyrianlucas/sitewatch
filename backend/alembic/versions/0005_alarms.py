"""Add alarms (gas, lost sensor and overdue check-in)

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

KINDS = ("h2s_high", "o2_low", "o2_high", "lel_high", "co_high", "sensor_lost", "check_overdue")


def upgrade() -> None:
    op.create_table(
        "alarms",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("space_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by_id", sa.Integer(), nullable=True),
        sa.Column("start_level", sa.Numeric(5, 1), nullable=True),
        sa.Column("worst_level", sa.Numeric(5, 1), nullable=True),
        sa.Column("alarm_level", sa.Numeric(5, 1), nullable=True),
        sa.CheckConstraint(
            f"kind IN ({', '.join(repr(kind) for kind in KINDS)})",
            name=op.f("ck_alarms_alarm_kind"),
        ),
        sa.CheckConstraint(
            "cleared_at IS NULL OR cleared_at >= started_at",
            name=op.f("ck_alarms_clear_after_start"),
        ),
        sa.ForeignKeyConstraint(
            ["acknowledged_by_id"], ["users.id"], name=op.f("fk_alarms_acknowledged_by_id")
        ),
        sa.ForeignKeyConstraint(["entry_id"], ["entries.id"], name=op.f("fk_alarms_entry_id")),
        sa.ForeignKeyConstraint(["space_id"], ["spaces.id"], name=op.f("fk_alarms_space_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alarms")),
    )
    op.create_index("ix_alarms_space_id", "alarms", ["space_id"])
    op.create_index(
        "uq_alarms_running",
        "alarms",
        ["space_id", "kind", sa.text("coalesce(entry_id, 0)")],
        unique=True,
        postgresql_where=sa.text("cleared_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("alarms")
