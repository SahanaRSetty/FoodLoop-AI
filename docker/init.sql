-- Runs once, when the Postgres data volume is first created.
-- Enables the pgvector extension used for RAG embeddings.
CREATE EXTENSION IF NOT EXISTS vector;
