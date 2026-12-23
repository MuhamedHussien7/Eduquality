
"""add google login codes

Revision ID: d47c713298ab
Revises: 0006
Create Date: 2026-12-23 13:43:25.367247
"""

from alembic import op
import sqlalchemy as sa


revision = "d47c713298ab"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "google_login_codes",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "consumed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "code_hash",
            name="uq_google_login_codes_hash",
        ),
    )

    op.create_index(
        "idx_google_login_codes_expires_at",
        "google_login_codes",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_google_login_codes_expires_at",
        table_name="google_login_codes",
    )
    op.drop_table("google_login_codes")
    