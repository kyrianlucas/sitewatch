"""Add spaces and audit events

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "spaces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("location", sa.String(100), nullable=False),
        sa.Column("is_open", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("max_entrants", sa.Integer(), nullable=False),
        sa.Column("check_in_minutes", sa.Integer(), nullable=False),
        sa.Column("h2s_max", sa.Numeric(5, 1), nullable=False),
        sa.Column("o2_min", sa.Numeric(5, 1), nullable=False),
        sa.Column("o2_max", sa.Numeric(5, 1), nullable=False),
        sa.Column("lel_max", sa.Numeric(5, 1), nullable=False),
        sa.Column("co_max", sa.Numeric(5, 1), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("max_entrants > 0", name=op.f("ck_spaces_max_entrants")),
        sa.CheckConstraint("check_in_minutes > 0", name=op.f("ck_spaces_check_in_minutes")),
        sa.CheckConstraint("o2_min < o2_max", name=op.f("ck_spaces_o2_range")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_spaces")),
    )
    op.create_index("uq_spaces_name_lower", "spaces", [sa.text("lower(name)")], unique=True)

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("space_id", sa.Integer(), nullable=True),
        sa.Column("actor_name", sa.String(100), nullable=False),
        sa.Column("space_name", sa.String(100), nullable=True),
        sa.Column("details", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], name=op.f("fk_audit_events_actor_id")),
        sa.ForeignKeyConstraint(["space_id"], ["spaces.id"], name=op.f("fk_audit_events_space_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(op.f("ix_audit_events_created_at"), "audit_events", ["created_at"])
    op.create_index(op.f("ix_audit_events_space_id"), "audit_events", ["space_id"])


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_table("spaces")
