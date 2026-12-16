"""seed_fssai_india_safety_sources_and_rules

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-16 19:00:00.000000

Seeds authoritative FSSAI (India) food-safety regulatory sources and procedural
rules without inventing numeric temperature or shelf-life thresholds.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FSSAI_SOURCES: tuple[tuple[str, str, str, str], ...] = (
    (
        "FSSAI — Food Safety and Standards (Recovery and Distribution of Surplus Food) Regulations, 2019",
        "Food Safety and Standards Authority of India (FSSAI)",
        "India",
        "https://www.fssai.gov.in/",
    ),
    (
        "FSSAI — Food Safety and Standards (Labelling and Display) Regulations, 2020",
        "Food Safety and Standards Authority of India (FSSAI)",
        "India",
        "https://www.fssai.gov.in/",
    ),
)

FSSAI_RULES: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "RULE_FSSAI_SURPLUS_SHELF_LIFE",
        "FSSAI — Food Safety and Standards (Recovery and Distribution of Surplus Food) Regulations, 2019",
        "FSSAI Surplus Food Shelf-Life and Handover Check",
        "Surplus food must be handed over well before expiry so it remains fit for consumption within its shelf life; human reviewer verifies date marking and pickup window.",
        "high",
        '{"check_type": "date_marking", "jurisdiction": "India", "numeric_thresholds_configured": false, "requires_human_review": true}',
    ),
    (
        "RULE_FSSAI_ALLERGEN_DISCLOSURE",
        "FSSAI — Food Safety and Standards (Labelling and Display) Regulations, 2020",
        "FSSAI Allergen Declaration Check (Regulation 5.14)",
        "Pre-packaged or prepared food items must declare major allergens (gluten-containing cereals, crustacea, fish, eggs, peanuts, soybeans, milk, tree nuts, sulphites) for human safety review.",
        "high",
        '{"check_type": "allergen_labeling", "jurisdiction": "India", "requires_human_review": true}',
    ),
)


def upgrade() -> None:
    for name, authority, jurisdiction, url in FSSAI_SOURCES:
        op.execute(
            f"""
            INSERT INTO safety_rule_sources (id, name, authority, jurisdiction, document_url, is_active)
            VALUES (gen_random_uuid(), '{name}', '{authority}', '{jurisdiction}', '{url}', true)
            ON CONFLICT (name) DO NOTHING;
            """
        )

    for rule_code, source_name, title, description, severity, cond_json in FSSAI_RULES:
        op.execute(
            f"""
            INSERT INTO safety_rules (
                id, source_id, rule_code, title, description, severity, condition_spec, is_active
            )
            SELECT
                gen_random_uuid(),
                srs.id,
                '{rule_code}',
                '{title}',
                '{description}',
                '{severity}',
                '{cond_json}'::jsonb,
                true
            FROM safety_rule_sources srs
            WHERE srs.name = '{source_name}'
            ON CONFLICT (rule_code) DO NOTHING;
            """
        )


def downgrade() -> None:
    rule_codes = ", ".join(f"'{r[0]}'" for r in FSSAI_RULES)
    op.execute(
        f"""
        DELETE FROM safety_rules sr
        WHERE sr.rule_code IN ({rule_codes})
          AND NOT EXISTS (
              SELECT 1 FROM safety_assessment_rules sar WHERE sar.safety_rule_id = sr.id
          );
        """
    )
    source_names = ", ".join(f"'{s[0]}'" for s in FSSAI_SOURCES)
    op.execute(
        f"""
        DELETE FROM safety_rule_sources srs
        WHERE srs.name IN ({source_names})
          AND NOT EXISTS (
              SELECT 1 FROM safety_rules sr WHERE sr.source_id = srs.id
          );
        """
    )
