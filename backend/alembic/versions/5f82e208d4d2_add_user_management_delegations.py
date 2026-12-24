
"""add user management delegations

Revision ID: 5f82e208d4d2
Revises: d47c713298ab
Create Date: 2026-12-24 13:55:52.785034
"""

from alembic import op
import sqlalchemy as sa


revision = "5f82e208d4d2"
down_revision = "d47c713298ab"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_management_delegations",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        sa.Column("user_role_id", sa.BigInteger(), nullable=False),
        sa.Column("granted_by", sa.BigInteger(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["user_role_id"],
            ["user_roles.id"],
            ondelete="RESTRICT",
            name="user_management_delegations_user_role_id_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"],
            ["users.id"],
            ondelete="RESTRICT",
            name="user_management_delegations_granted_by_fkey",
        ),
        sa.CheckConstraint(
            "(is_active AND revoked_at IS NULL) OR "
            "(NOT is_active AND revoked_at IS NOT NULL)",
            name="ck_user_management_delegations_active_revoked",
        ),
    )

    op.create_index(
        "ix_user_management_delegations_user_role_id",
        "user_management_delegations",
        ["user_role_id"],
    )

    op.create_index(
        "uq_user_management_delegations_active_user_role",
        "user_management_delegations",
        ["user_role_id"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )

    op.create_index(
        "ix_user_management_delegations_is_active",
        "user_management_delegations",
        ["is_active"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_user_management_delegations_is_active",
        table_name="user_management_delegations",
    )
    op.drop_index(
        "uq_user_management_delegations_active_user_role",
        table_name="user_management_delegations",
    )
    op.drop_index(
        "ix_user_management_delegations_user_role_id",
        table_name="user_management_delegations",
    )
    op.drop_table("user_management_delegations")
