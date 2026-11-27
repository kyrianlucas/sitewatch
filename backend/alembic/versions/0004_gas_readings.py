"""Add gas readings (H2S, O2, LEL and CO levels from each space's monitor)

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gas_readings",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("space_id", sa.Integer(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("h2s", sa.Numeric(5, 1), nullable=False),
        sa.Column("o2", sa.Numeric(5, 1), nullable=False),
        sa.Column("lel", sa.Numeric(5, 1), nullable=False),
        sa.Column("co", sa.Numeric(5, 1), nullable=False),
        sa.ForeignKeyConstraint(
            ["space_id"], ["spaces.id"], name=op.f("fk_gas_readings_space_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gas_readings")),
    )
    op.create_index(
        "ix_gas_readings_space_id_recorded_at", "gas_readings", ["space_id", "recorded_at"]
    )


def downgrade() -> None:
    op.drop_table("gas_readings")
