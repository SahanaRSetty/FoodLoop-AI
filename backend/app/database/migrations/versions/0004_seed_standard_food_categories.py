"""seed_standard_food_categories

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16 14:10:00.000000

Seeds a standard set of food categories into `food_categories` idempotently.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STANDARD_CATEGORIES: tuple[tuple[str, str, str, int, bool], ...] = (
    ("bakery", "Bakery & Bread", "ambient", 48, True),
    ("fresh_produce", "Fresh Produce", "chilled", 72, True),
    ("dairy_eggs", "Dairy & Eggs", "chilled", 96, True),
    ("dry_pantry", "Dry & Canned Goods", "ambient", 720, False),
    ("frozen_meals", "Frozen Meals & Proteins", "frozen", 720, True),
    ("prepared_hot", "Prepared Hot Food", "hot_held", 4, True),
)


def upgrade() -> None:
    for code, name, default_storage, shelf_life_hours, is_perishable in STANDARD_CATEGORIES:
        perishable_sql = "true" if is_perishable else "false"
        op.execute(
            f"""
            INSERT INTO food_categories (
                id, code, name, default_storage, default_shelf_life_hours, is_perishable, is_active
            )
            VALUES (
                gen_random_uuid(), '{code}', '{name}', '{default_storage}',
                {shelf_life_hours}, {perishable_sql}, true
            )
            ON CONFLICT (code) DO NOTHING;
            """
        )


def downgrade() -> None:
    codes_sql = ", ".join(f"'{c[0]}'" for c in STANDARD_CATEGORIES)
    op.execute(
        f"""
        DELETE FROM food_categories fc
        WHERE fc.code IN ({codes_sql})
          AND NOT EXISTS (SELECT 1 FROM donation_items di WHERE di.food_category_id = fc.id)
          AND NOT EXISTS (SELECT 1 FROM ngo_accepted_categories nac WHERE nac.food_category_id = fc.id);
        """
    )
