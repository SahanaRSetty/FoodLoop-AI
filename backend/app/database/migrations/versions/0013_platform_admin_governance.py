"""platform_admin_governance

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-17 13:30:00.000000

Adds platform-admin governance support:
- Seeds the `platform_admin` role and explicit `platform_admin:*` permissions
- Adds nullable suspension audit columns (`suspended_at`, `suspended_reason`, `suspended_by_user_id`)
  to `users` and `organisations`
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PLATFORM_ADMIN_PERMISSIONS: tuple[tuple[str, str], ...] = (
    ("platform_admin:overview:read", "View platform-wide administrative overview metrics"),
    ("platform_admin:users:read", "List and inspect user accounts and memberships"),
    ("platform_admin:users:suspend", "Suspend and reactivate user accounts"),
    ("platform_admin:organisations:read", "List and inspect organisations and verification status"),
    ("platform_admin:organisations:suspend", "Suspend and reactivate organisations"),
    ("platform_admin:roles:read", "View platform roles, permissions, and user role assignments"),
    ("platform_admin:roles:manage", "Assign and revoke platform roles"),
    ("platform_admin:memberships:manage", "Manage organisation membership roles"),
    ("platform_admin:audit:read", "View platform-wide administrative audit history"),
)


def upgrade() -> None:
    op.add_column("users", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("suspended_reason", sa.Text(), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "suspended_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_users_is_active", "users", ["is_active"], unique=False)

    op.add_column("organisations", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("organisations", sa.Column("suspended_reason", sa.Text(), nullable=True))
    op.add_column(
        "organisations",
        sa.Column(
            "suspended_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_organisations_is_active", "organisations", ["is_active"], unique=False)

    op.execute(
        """
        INSERT INTO roles (id, name, description, is_system)
        VALUES (
            gen_random_uuid(),
            'platform_admin',
            'Platform-wide governance administrator with explicit user, organisation, role, and audit permissions',
            true
        )
        ON CONFLICT (name) DO NOTHING;
        """
    )

    for perm_key, desc in PLATFORM_ADMIN_PERMISSIONS:
        op.execute(
            f"""
            INSERT INTO role_permissions (id, role_id, permission_key, description)
            SELECT gen_random_uuid(), r.id, '{perm_key}', '{desc}'
            FROM roles r
            WHERE r.name = 'platform_admin'
            ON CONFLICT (role_id, permission_key) DO NOTHING;
            """
        )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permissions rp
        USING roles r
        WHERE rp.role_id = r.id
          AND r.name = 'platform_admin'
          AND rp.permission_key LIKE 'platform_admin:%';
        """
    )
    op.execute(
        """
        DELETE FROM roles r
        WHERE r.name = 'platform_admin'
          AND r.is_system = true
          AND NOT EXISTS (SELECT 1 FROM user_platform_roles upr WHERE upr.role_id = r.id)
          AND NOT EXISTS (SELECT 1 FROM role_permissions rp WHERE rp.role_id = r.id);
        """
    )
    op.drop_index("ix_organisations_is_active", table_name="organisations")
    op.drop_column("organisations", "suspended_by_user_id")
    op.drop_column("organisations", "suspended_reason")
    op.drop_column("organisations", "suspended_at")

    op.drop_index("ix_users_is_active", table_name="users")
    op.drop_column("users", "suspended_by_user_id")
    op.drop_column("users", "suspended_reason")
    op.drop_column("users", "suspended_at")
