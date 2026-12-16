"""seed_safety_rule_sources_and_rules

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-16 14:32:00.000000

Seeds identifiable authoritative food-safety rule sources and baseline procedural
safety rules (without inventing numeric temperature or shelf-life thresholds).
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCES: tuple[tuple[str, str, str, str], ...] = (
    (
        "FDA Food Code (2022) — Time/Temperature Control & Donation Guidance",
        "U.S. Food and Drug Administration (FDA)",
        "United States (Model Code)",
        "https://www.fda.gov/food/fda-food-code/food-code-2022",
    ),
    (
        "USDA FSIS — Food Donation & Safe Food Handling",
        "USDA Food Safety and Inspection Service (FSIS)",
        "United States",
        "https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/food-safety-basics/food-donation",
    ),
    (
        "Codex Alimentarius — General Principles of Food Hygiene (CXC 1-1969, Rev. 2022)",
        "FAO / WHO Codex Alimentarius Commission",
        "International",
        "https://www.fao.org/fao-who-codexalimentarius/codex-texts/codes-of-practice/en/",
    ),
)

# (rule_code, source_name, title, description, severity, condition_spec_json)
RULES: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "RULE_PACKAGING_INTEGRITY",
        "FDA Food Code (2022) — Time/Temperature Control & Donation Guidance",
        "Intact Packaging and Tamper-Evidence Check",
        "Donated food packaging must be intact, uncompromised, and free of visible damage, leaks, or signs of contamination.",
        "high",
        '{"check_type": "packaging_condition", "requires_human_review": true}',
    ),
    (
        "RULE_ALLERGEN_DECLARATION",
        "FDA Food Code (2022) — Time/Temperature Control & Donation Guidance",
        "Allergen and Ingredient Labeling Disclosure",
        "Prepared or packaged food items must include ingredient/allergen information or be flagged for human reviewer verification.",
        "high",
        '{"check_type": "allergen_labeling", "requires_human_review": true}',
    ),
    (
        "RULE_COLD_CHAIN_DOCUMENTATION",
        "USDA FSIS — Food Donation & Safe Food Handling",
        "Temperature & Storage Condition Documentation",
        "Perishable or temperature-controlled donations must record storage requirement and handling evidence for human review; numeric jurisdiction limits are not hardcoded.",
        "high",
        '{"check_type": "storage_documentation", "numeric_thresholds_configured": false, "requires_human_review": true}',
    ),
    (
        "RULE_USE_BY_DATE_VERIFICATION",
        "Codex Alimentarius — General Principles of Food Hygiene (CXC 1-1969, Rev. 2022)",
        "Date Marking and Traceability Check",
        "Items must have verifiable preparation or use-by date marking and donor traceability recorded for human safety review.",
        "medium",
        '{"check_type": "date_marking", "requires_human_review": true}',
    ),
)


def upgrade() -> None:
    for name, authority, jurisdiction, url in SOURCES:
        op.execute(
            f"""
            INSERT INTO safety_rule_sources (id, name, authority, jurisdiction, document_url, is_active)
            VALUES (gen_random_uuid(), '{name}', '{authority}', '{jurisdiction}', '{url}', true)
            ON CONFLICT (name) DO NOTHING;
            """
        )

    for rule_code, source_name, title, description, severity, cond_json in RULES:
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
    rule_codes = ", ".join(f"'{r[0]}'" for r in RULES)
    op.execute(
        f"""
        DELETE FROM safety_rules sr
        WHERE sr.rule_code IN ({rule_codes})
          AND NOT EXISTS (
              SELECT 1 FROM safety_assessment_rules sar WHERE sar.safety_rule_id = sr.id
          );
        """
    )
    source_names = ", ".join(f"'{s[0]}'" for s in SOURCES)
    op.execute(
        f"""
        DELETE FROM safety_rule_sources srs
        WHERE srs.name IN ({source_names})
          AND NOT EXISTS (
              SELECT 1 FROM safety_rules sr WHERE sr.source_id = srs.id
          );
        """
    )
