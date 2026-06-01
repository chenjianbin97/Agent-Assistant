-- Migration: Add pgvector columns, create indexes, clean up Qdrant vestiges
-- Run: psql -U postgres -d assistant_agent -f migrations/001_pgvector.sql

BEGIN;

-- 0. Enable extensions (idempotent)
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 1. Add new columns
ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedding vector(1024);
ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS tsvector_content text;

-- 2. Drop Qdrant vector_id column
ALTER TABLE document_chunks DROP COLUMN IF EXISTS vector_id;

-- 3. Create HNSW index for dense vector search (cosine distance)
--    Fallback: if pgvector is too old for HNSW, replace with IVFFlat (see commented block below)
CREATE INDEX IF NOT EXISTS idx_chunks_embedding ON document_chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 200);

-- 4. Create expression index for tsvector full-text search
CREATE INDEX IF NOT EXISTS idx_chunks_tsvector ON document_chunks
  USING GIN (to_tsvector('simple', COALESCE(tsvector_content, '')));

COMMIT;

-- ==========================================================================
-- Fallback for older pgvector without HNSW support:
--   Comment out the HNSW index above and uncomment the block below instead.
-- ==========================================================================
-- CREATE INDEX IF NOT EXISTS idx_chunks_embedding ON document_chunks
--   USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
