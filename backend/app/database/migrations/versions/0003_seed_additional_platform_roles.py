"""seed_additional_platform_roles

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 11:55:00.000000

Seeds additional platform roles required by Phase 2d RBAC:
- donor
- logistics_coordinator
- verifier
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_ROLES: tuple[str, ...] = ("donor", "logistics_coordinator", "verifier")


def upgrade() -> None:
    for role_name in NEW_ROLES:
        op.execute(
            f"""
            INSERT INTO roles (id, name, description, is_system)
            VALUES (gen_random_uuid(), '{role_name}', 'System platform role: {role_name}', true)
            ON CONFLICT (name) DO NOTHING;
            """
        )


def downgrade() -> None:
    role_list = ", ".join(f"'{r}'" for r in NEW_ROLES)
    op.execute(
        f"""
        DELETE FROM roles r
        WHERE r.name IN ({role_list})
          AND r.is_system = true
          AND NOT EXISTS (SELECT 1 FROM user_platform_roles upr WHERE upr.role_id = r.id)
          AND NOT EXISTS (SELECT 1 FROM role_permissions rp WHERE rp.role_id = r.id);
        """
    )
