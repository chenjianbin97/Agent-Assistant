# pg_search BM25 Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace ts_rank-based sparse search with ParadeDB pg_search BM25 in RetrievalService.

**Architecture:** Switch Docker image to paradedb/paradedb:pg15, create BM25 index on document_chunks, rewrite _sparse_search to use `@@@` operator + `paradedb.score()`. Dense search, RRF fusion, and rerank remain unchanged.

**Tech Stack:** PostgreSQL 15, ParadeDB pg_search, SQLAlchemy async, Python 3.12

---

### Task 1: Switch Docker image to ParadeDB

**Files:**
- Modify: `docker-compose.yml:6`

- [ ] **Step 1: Change PostgreSQL image**

```yaml
# docker-compose.yml line 6
-    image: pgvector/pgvector:pg15
+    image: paradedb/paradedb:pg15
```

- [ ] **Step 2: Pull the new image and verify**

```bash
docker compose pull postgres
docker compose up -d postgres
docker exec assistant-postgres psql -U postgres -d assistant_agent -c "CREATE EXTENSION IF NOT EXISTS pg_search; SELECT extname, extversion FROM pg_extension WHERE extname IN ('pg_search', 'vector');"
```

Expected: both `pg_search` and `vector` show as installed extensions.

- [ ] **Step 3: Commit**

```bash
git add docker-compose.yml
git commit -m "chore: switch PG image to paradedb/paradedb:pg15 for pg_search support"
```

---

### Task 2: Create BM25 index in init_db

**Files:**
- Modify: `backend/core/database.py:44-47`

- [ ] **Step 1: Add BM25 index creation after create_all**

```python
# backend/core/database.py
from sqlalchemy import text  # add to existing imports

async def init_db():
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # BM25 full-text search index via pg_search
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_chunks_bm25 "
            "ON document_chunks USING bm25 (id, content, kb_id, document_id) "
            "WITH (key_field = 'id')"
        ))
```

- [ ] **Step 2: Verify index creation**

```bash
docker exec assistant-postgres psql -U postgres -d assistant_agent -c "\di idx_chunks_bm25"
```

Expected: shows `idx_chunks_bm25` index on `document_chunks` using `bm25` access method.

- [ ] **Step 3: Commit**

```bash
git add backend/core/database.py
git commit -m "feat: create BM25 index on document_chunks in init_db"
```

---

### Task 3: Rewrite _sparse_search with pg_search BM25

**Files:**
- Modify: `backend/knowledge/retrieval.py:119-159`

- [ ] **Step 1: Replace _sparse_search method**

Replace the entire `_sparse_search` method (lines 119-159) with:

```python
    async def _sparse_search(
        self,
        db,
        query_text,
        kb_ids,
        doc_ids,
        limit,
    ):
        """BM25 keyword search via pg_search."""
        from sqlalchemy import desc

        query = select(
            DocumentChunk.id,
            DocumentChunk.content,
            DocumentChunk.document_id,
            DocumentChunk.kb_id,
            func.paradedb.score(DocumentChunk.id).label("score"),
        ).where(
            DocumentChunk.content.op("@@@")(query_text),
            DocumentChunk.kb_id.in_(kb_ids),
        )

        if doc_ids:
            query = query.where(DocumentChunk.document_id.in_(doc_ids))

        query = query.order_by(desc(text("score"))).limit(limit)

        result = await db.execute(query)
        return [
            {
                "id": row.id,
                "content": row.content,
                "document_id": row.document_id,
                "kb_id": row.kb_id,
                "score": float(row.score) if row.score is not None else 0.0,
            }
            for row in result
        ]
```

- [ ] **Step 2: Verify imports at top of retrieval.py**

Ensure `text` is imported from sqlalchemy (check existing imports):

```python
from sqlalchemy import func, select, text
```

If `text` is missing from the import, add it. `func` and `select` are already imported.

- [ ] **Step 3: Commit**

```bash
git add backend/knowledge/retrieval.py
git commit -m "feat: replace ts_rank sparse search with pg_search BM25"
```

---

### Task 4: Update retrieve() to pass raw question text

**Files:**
- Modify: `backend/knowledge/retrieval.py:161-172`

- [ ] **Step 1: Remove query_to_tsquery call in retrieve()**

In the `retrieve` method, change lines 171-172:

```python
# Before (lines 171-172):
        query_vector = await self.embedding_service.embed_dense([question])
        query_tokens = self.embedding_service.query_to_tsquery(question)

# After:
        query_vector = await self.embedding_service.embed_dense([question])
```

And update the `_sparse_search` call on line 182 from:

```python
            self._sparse_search(db, query_tokens, kb_ids, doc_ids, candidate_limit),
```

to:

```python
            self._sparse_search(db, question, kb_ids, doc_ids, candidate_limit),
```

- [ ] **Step 2: Commit**

```bash
git add backend/knowledge/retrieval.py
git commit -m "refactor: pass raw question to BM25 sparse search, remove query_to_tsquery"
```

---

### Task 5: Remove query_to_tsquery from EmbeddingService

**Files:**
- Modify: `backend/llm/embedding.py:106-109`

- [ ] **Step 1: Delete query_to_tsquery method**

Remove lines 106-109 from `backend/llm/embedding.py`:

```python
# Remove these lines:
    def query_to_tsquery(self, question: str) -> str:
        """Convert user question to plainto_tsquery input via jieba tokenization."""
        tokens = self.tokenize_for_tsvector(question)
        return tokens  # caller uses: plainto_tsquery('simple', tokens)
```

Note: `tokenize_for_tsvector` is kept because it is still used by `document_tasks.py:439` and `system_backend.py:106` for populating `tsvector_content`.

- [ ] **Step 2: Commit**

```bash
git add backend/llm/embedding.py
git commit -m "refactor: remove unused query_to_tsquery method"
```

---

### Task 6: Update tests

**Files:**
- Modify: `backend/tests/test_vector_ops.py:24-29`

- [ ] **Step 1: Remove test_query_to_tsquery test**

Delete the `test_query_to_tsquery` method (lines 24-29):

```python
# Remove this method:
    def test_query_to_tsquery(self):
        result = self.es.query_to_tsquery("机器学习是什么")
        assert len(result) > 0
        # jieba splits "机器学习" into "机器" + "学习"; verify meaningful tokens exist
        assert "机器" in result
        assert "学习" in result
```

- [ ] **Step 2: Run existing tests to verify nothing is broken**

```bash
cd backend && D:/conda/envs/assistant-agent/python.exe -m pytest tests/test_vector_ops.py -v
```

Expected: all remaining tests pass (TestTsvectorHelpers: 2 tests for tokenize_chinese + tokenize_empty, TestRRFFusion: 3 tests for rrf_combines_rankings + rrf_single_channel + rrf_respects_top_k).

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_vector_ops.py
git commit -m "test: remove test_query_to_tsquery (method removed)"
```

---

### Task 7: Integration smoke test

**Files:**
- None (manual verification)

- [ ] **Step 1: Restart backend and trigger a RAG query**

```bash
# Ensure PG is running with new image
docker compose up -d postgres
# Wait for PG to be healthy, then restart backend
```

Send a test query through the API (e.g., via the frontend chat or curl) that triggers RAG retrieval. Verify in the backend logs that:

```
[RAG召回] question='...' 召回数=N
  [1] score=0.XXXX content='...'
```

Expected: retrieval returns results with meaningful rerank scores, no errors about tsvector or query_to_tsquery.

- [ ] **Step 2: Check for errors in logs**

```bash
# Check backend log for any errors related to pg_search or @@ operator
grep -i "error\|exception\|pg_search\|@@@" backend/logs/*.log 2>/dev/null || echo "No relevant errors found"
```

---

## Notes

- `tokenize_for_tsvector` is intentionally kept — it is used by `document_tasks.py:439` and `system_backend.py:106` for populating `tsvector_content` during document ingestion. Column cleanup is scoped to a follow-up PR.
- BM25 scores are on a different scale than ts_rank scores, but RRF fusion only uses ranks (not absolute scores), so this does not affect the fused results.
- The `@@@` operator works with plain Chinese text — no jieba pre-tokenization needed for the query side.
