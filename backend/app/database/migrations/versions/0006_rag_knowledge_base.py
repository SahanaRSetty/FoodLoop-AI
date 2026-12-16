"""rag_knowledge_base

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16 16:15:00.000000

Creates `knowledge_documents` and `knowledge_chunks` (with pgvector `vector(384)`
column) and seeds baseline authoritative food-safety guidance documents and chunks
preserving source attribution, jurisdiction, and source URLs.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEEDED_DOCS: tuple[dict[str, str], ...] = (
    {
        "title": "FDA Food Code 2022 — Donation & Food Handling Guidance",
        "source_name": "U.S. Food and Drug Administration (FDA)",
        "source_url": "https://www.fda.gov/food/fda-food-code/food-code-2022",
        "jurisdiction": "United States (Model Code)",
        "document_type": "food_safety_guidance",
        "version": "2022",
        "text": (
            "FDA Food Code 2022 provides model food safety provisions for retail and foodservice "
            "establishments. Donated food must be protected from contamination, maintain intact "
            "packaging, and include accurate allergen and ingredient declarations. Jurisdiction-specific "
            "temperature and holding requirements must be verified by an authorised human food-safety reviewer."
        ),
    },
    {
        "title": "USDA FSIS — Food Donation and Safe Food Handling",
        "source_name": "USDA Food Safety and Inspection Service (FSIS)",
        "source_url": "https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/food-safety-basics/food-donation",
        "jurisdiction": "United States",
        "document_type": "food_safety_guidance",
        "version": "2024",
        "text": (
            "USDA FSIS guidance on food donation emphasizes wholesome food handling, cold-chain "
            "documentation for perishable products, clear date marking, and separation of damaged or "
            "recalled items. Automated checks support documentation review only; human inspection is required."
        ),
    },
    {
        "title": "Codex Alimentarius — General Principles of Food Hygiene (CXC 1-1969)",
        "source_name": "FAO / WHO Codex Alimentarius Commission",
        "source_url": "https://www.fao.org/fao-who-codexalimentarius/codex-texts/codes-of-practice/en/",
        "jurisdiction": "International",
        "document_type": "food_safety_guidance",
        "version": "CXC 1-1969 Rev. 2022",
        "text": (
            "Codex Alimentarius General Principles of Food Hygiene establish international hygiene "
            "practices including traceability, lot and date-marking records, allergen control, and "
            "hygienic transport. Local national regulations (such as FSSAI in India) govern binding compliance."
        ),
    },
)


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("jurisdiction", sa.String(length=100), nullable=True),
        sa.Column("document_type", sa.String(length=64), server_default="food_safety_guidance", nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("retrieval_timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(title)) > 0", name=op.f("ck_knowledge_documents_title_nonempty")),
        sa.CheckConstraint("length(trim(source_name)) > 0", name=op.f("ck_knowledge_documents_source_name_nonempty")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_documents")),
    )
    op.create_index(op.f("ix_knowledge_documents_content_hash"), "knowledge_documents", ["content_hash"], unique=True)
    op.create_index(op.f("ix_knowledge_documents_is_active"), "knowledge_documents", ["is_active"], unique=False)
    op.create_index(op.f("ix_knowledge_documents_jurisdiction"), "knowledge_documents", ["jurisdiction"], unique=False)
    op.create_index(op.f("ix_knowledge_documents_source_name"), "knowledge_documents", ["source_name"], unique=False)

    op.create_table(
        "knowledge_chunks",
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=384), nullable=True),
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
        sa.Column("chunk_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("chunk_index >= 0", name=op.f("ck_knowledge_chunks_chunk_index_nonneg")),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.id"], name="fk_knowledge_chunks_doc_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_chunks")),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunks_doc_idx"),
    )
    op.create_index(op.f("ix_knowledge_chunks_document_id"), "knowledge_chunks", ["document_id"], unique=False)

    # Seed baseline authoritative food-safety guidance documents and chunks
    for doc in SEEDED_DOCS:
        content_hash = hashlib.sha256(doc["text"].encode("utf-8")).hexdigest()
        title_esc = doc["title"].replace("'", "''")
        source_esc = doc["source_name"].replace("'", "''")
        url_esc = doc["source_url"].replace("'", "''")
        jur_esc = doc["jurisdiction"].replace("'", "''")
        ver_esc = doc["version"].replace("'", "''")
        text_esc = doc["text"].replace("'", "''")
        tok_est = len(doc["text"].split())

        op.execute(
            f"""
            INSERT INTO knowledge_documents (
                id, title, source_name, source_url, jurisdiction, document_type,
                version, is_active, raw_text, content_hash
            )
            VALUES (
                gen_random_uuid(), '{title_esc}', '{source_esc}', '{url_esc}',
                '{jur_esc}', '{doc["document_type"]}', '{ver_esc}', true,
                '{text_esc}', '{content_hash}'
            )
            ON CONFLICT (content_hash) DO NOTHING;
            """
        )
        op.execute(
            f"""
            INSERT INTO knowledge_chunks (
                id, document_id, chunk_index, content, token_estimate, chunk_metadata
            )
            SELECT
                gen_random_uuid(),
                kd.id,
                0,
                kd.raw_text,
                {tok_est},
                jsonb_build_object(
                    'title', kd.title,
                    'source_name', kd.source_name,
                    'source_url', kd.source_url,
                    'jurisdiction', kd.jurisdiction,
                    'version', kd.version
                )
            FROM knowledge_documents kd
            WHERE kd.content_hash = '{content_hash}'
            ON CONFLICT (document_id, chunk_index) DO NOTHING;
            """
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_knowledge_chunks_document_id"), table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index(op.f("ix_knowledge_documents_source_name"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_jurisdiction"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_is_active"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_content_hash"), table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
