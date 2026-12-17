"""rag_vector_index

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-17 13:00:00.000000

Adds a non-destructive pgvector HNSW cosine-similarity index on `knowledge_chunks.embedding`.
Preserves all existing knowledge documents, chunks, and 384-dim vector column definition.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_embedding_hnsw "
        "ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_hnsw")
