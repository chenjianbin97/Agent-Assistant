# Qdrant → pgvector 迁移 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate vector storage from Qdrant to pgvector, unifying all data in PostgreSQL with single-table transactions.

**Architecture:** Dense vectors stored as pgvector `vector(1024)` type with HNSW index; sparse lexical search rebuilt as jieba + `tsvector` with GIN index; hybrid search implemented as application-layer RRF fusion. Qdrant service, VectorStoreService, and reconcile task are deleted.

**Tech Stack:** PostgreSQL 15 + pgvector extension, SQLAlchemy async, jieba, arq

**Spec:** `docs/superpowers/specs/2026-05-29-qdrant-to-pgvector-migration-design.md`

---

### Task 1: Schema migration — model update + SQL

**Files:**
- Modify: `backend/models/knowledge_base.py:74-89`

- [ ] **Step 1: Update DocumentChunk model**

Replace the `DocumentChunk` class in `backend/models/knowledge_base.py` (lines 74-95):

```python
from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey, Table, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector
from core.database import Base


class DocumentChunk(Base):
    """Document chunk model — metadata, content, dense vector, and tsvector all in one row."""

    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    kb_id = Column(String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=True)
    content_hash = Column(String(64), nullable=True, index=True)  # SHA256 for deduplication
    embedding = Column(Vector(1024), nullable=True)  # pgvector dense vector
    tsvector_content = Column(Text, nullable=True)  # jieba-tokenized text for to_tsvector('simple', ...)
    chunk_index = Column(Integer, nullable=False)
    start_pos = Column(Integer, nullable=True)
    end_pos = Column(Integer, nullable=True)
    token_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    document = relationship("Document", back_populates="chunks")

    def __repr__(self):
        return f"<DocumentChunk {self.document_id}:{self.chunk_index}>"
```

Key changes:
- Remove `vector_id` column (was Qdrant point ID)
- Add `embedding` as `Vector(1024)` from pgvector
- Add `tsvector_content` as `Text` — stores jieba-tokenized text for `to_tsvector('simple', ...)`
- `content` stays `Text` (was already there but unused)

- [ ] **Step 2: Create migration SQL for existing databases**

Create `backend/migrations/001_pgvector.sql`:

```sql
-- Migration: Add pgvector columns, create indexes, clean up Qdrant vestiges
-- Run: psql -U postgres -d assistant_agent -f migrations/001_pgvector.sql

BEGIN;

-- 1. Add new columns
ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedding vector(1024);
ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS tsvector_content text;

-- 2. Drop Qdrant vector_id column
ALTER TABLE document_chunks DROP COLUMN IF EXISTS vector_id;

-- 3. Create HNSW index for dense vector search (cosine distance)
CREATE INDEX IF NOT EXISTS idx_chunks_embedding ON document_chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 200);

-- 4. Create expression index for tsvector
CREATE INDEX IF NOT EXISTS idx_chunks_tsvector ON document_chunks
  USING GIN (to_tsvector('simple', COALESCE(tsvector_content, '')));

COMMIT;
```

- [ ] **Step 3: Check pgvector extension is enabled**

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
```

If `hnsw` index type is not available (older pgvector), fall back to `ivfflat`:

```sql
CREATE INDEX IF NOT EXISTS idx_chunks_embedding ON document_chunks
  USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
```

- [ ] **Step 4: Verify model imports work**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "from models import DocumentChunk; print('OK')"`
Expected: "OK" (no import errors)

- [ ] **Step 5: Commit**

```bash
git add backend/models/knowledge_base.py backend/migrations/001_pgvector.sql
git commit -m "feat: add pgvector columns to document_chunks, remove Qdrant vector_id

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 2: Config cleanup — remove Qdrant settings

**Files:**
- Modify: `backend/core/config.py:30-33`
- Modify: `.env.example:18-21`

- [ ] **Step 1: Remove Qdrant config from Settings class**

In `backend/core/config.py`, delete lines 30-33:

```python
    # Qdrant settings
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "documents"
```

- [ ] **Step 2: Remove Qdrant config from .env.example**

In `.env.example`, delete lines 18-21:

```
# Qdrant配置
QDRANT_HOST=localhost
QDRANT_PORT=6333
QDRANT_COLLECTION=documents
```

- [ ] **Step 3: Verify config loads without Qdrant**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "from core.config import get_settings; s = get_settings(); print('Config OK, no qdrant_host:', not hasattr(s, 'qdrant_host'))"`
Expected: `Config OK, no qdrant_host: True`

- [ ] **Step 4: Commit**

```bash
git add backend/core/config.py .env.example
git commit -m "feat: remove Qdrant configuration settings

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 3: Docker + dependencies cleanup

**Files:**
- Modify: `docker-compose.yml`
- Modify: `backend/requirements.txt`
- Modify: `.env`

- [ ] **Step 1: Remove Qdrant service from docker-compose.yml**

In `docker-compose.yml`, delete lines 32-39 (the `qdrant` service block):

```yaml
  # Qdrant向量数据库
  qdrant:
    image: qdrant/qdrant:latest
    container_name: assistant-qdrant
    ports:
      - "17333:6333"
    volumes:
      - qdrant_data:/qdrant/storage
```

Also delete `qdrant_data` from the `volumes:` section at bottom.

In the `worker` service, remove `qdrant` from `depends_on`, and remove the Qdrant env vars:
```yaml
      - QDRANT_HOST=qdrant
      - QDRANT_PORT=6333
```

- [ ] **Step 2: Remove qdrant-client from requirements.txt**

In `backend/requirements.txt`, change line 14:
```
# qdrant-client>=1.10.0  # REMOVED — migrated to pgvector
```

- [ ] **Step 3: Remove Qdrant lines from .env**

Remove from `.env`:
```
QDRANT_HOST=localhost
QDRANT_PORT=6333
QDRANT_COLLECTION=documents
```

- [ ] **Step 4: Verify docker-compose config is valid**

Run: `docker-compose config -q` (if Docker available)
Expected: silent (no errors)

- [ ] **Step 5: Commit**

```bash
git add docker-compose.yml backend/requirements.txt .env
git commit -m "feat: remove Qdrant from Docker, dependencies, and env

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 4: Add jieba→tsvector helper to EmbeddingService

**Files:**
- Modify: `backend/services/llm/embedding_service.py`

- [ ] **Step 1: Add tsvector generation methods**

Add two methods to `EmbeddingService` class (after the `embed_texts` method):

```python
    def tokenize_for_tsvector(self, text: str) -> str:
        """Tokenize text with jieba, return space-joined tokens for to_tsvector('simple', ...)."""
        words = list(jieba.cut(text))
        words = [w.strip() for w in words if len(w.strip()) > 1]
        return " ".join(words)

    def query_to_tsquery(self, question: str) -> str:
        """Convert user question to plainto_tsquery input via jieba tokenization."""
        tokens = self.tokenize_for_tsvector(question)
        return tokens  # caller uses: plainto_tsquery('simple', tokens)
```

These are sync methods (CPU-bound jieba operations). Call via `run_in_executor` if needed.

- [ ] **Step 2: Verify methods work**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "
from services.llm.embedding_service import EmbeddingService
es = EmbeddingService()
tokens = es.tokenize_for_tsvector('什么是人工智能')
print('Tokens:', tokens)
assert len(tokens) > 0
print('OK')
"`

- [ ] **Step 3: Commit**

```bash
git add backend/services/llm/embedding_service.py
git commit -m "feat: add jieba tokenization helpers for tsvector

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 5: Refactor DocumentProcessor — write to PG instead of Qdrant

**Files:**
- Modify: `backend/core/document_tasks.py`

- [ ] **Step 1: Remove Qdrant import, add SQLAlchemy imports**

In `backend/core/document_tasks.py`:

Remove:
```python
from services.knowledge import VectorStoreService
```

Add (if not already present):
```python
from sqlalchemy.dialects.postgresql import insert
```

- [ ] **Step 2: Remove VectorStoreService from DocumentProcessor.__init__**

In `DocumentProcessor.__init__`, remove:
```python
self.vector_store = VectorStoreService()
```

- [ ] **Step 3: Rewrite _embed_and_store to write chunk content + vectors to PG**

Replace the entire `_embed_and_store` method:

```python
    async def _embed_and_store(self, doc: Document, chunks: List[str], chunk_ids: List[str]) -> bool:
        """Embed chunks and write content + vectors directly to document_chunks."""
        try:
            doc_name = doc.original_filename
            embed_batch_size = 20

            for i in range(0, len(chunks), embed_batch_size):
                batch = chunks[i:i + embed_batch_size]
                batch_ids = chunk_ids[i:i + embed_batch_size]

                batch_vectors = await self.embedding_service.embed_dense(batch)

                for j, chunk_id in enumerate(batch_ids):
                    jieba_tokens = self.embedding_service.tokenize_for_tsvector(batch[j])
                    await self.db.execute(
                        update(DocumentChunk)
                        .where(DocumentChunk.id == chunk_id)
                        .values(
                            content=batch[j],
                            content_hash=hashlib.sha256(batch[j].encode("utf-8")).hexdigest(),
                            embedding=batch_vectors[j],
                            tsvector_content=jieba_tokens,
                        )
                    )

                log.info(f"已写入批次 {i // embed_batch_size + 1} ({len(batch_ids)} 个向量) 到 pgvector")

            log.info(f"共存储 {len(chunk_ids)} 个向量到 pgvector")
            return True

        except Exception as e:
            log.error(f"Embedding 存储错误: {e}")
            raise
```

Requires adding `update` import at top:
```python
from sqlalchemy import select, update
```

- [ ] **Step 4: Update _cleanup_existing_chunks — remove Qdrant deletion**

In `_cleanup_existing_chunks`, remove the Qdrant deletion call. The method should only delete DB rows (PG cascade handles the rest):

Replace:
```python
        deleted_count = len(existing_chunks)
        # chunk.id 即 Qdrant point ID，按 document_id payload filter 删除
        import asyncio
        await asyncio.to_thread(self.vector_store.delete_vectors_by_document_id, doc.id)
        log.info(f"已删除文档 {doc.id} 的向量")

        for chunk in existing_chunks:
            await self.db.delete(chunk)
```

With:
```python
        deleted_count = len(existing_chunks)
        for chunk in existing_chunks:
            await self.db.delete(chunk)
```

- [ ] **Step 5: Remove delete_document_vectors method**

Delete the entire `delete_document_vectors` method from `DocumentProcessor` (lines 414-424). PG cascade handles this now.

- [ ] **Step 6: Verify syntax**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "import py_compile; py_compile.compile('core/document_tasks.py', doraise=True); print('Syntax OK')"`

- [ ] **Step 7: Commit**

```bash
git add backend/core/document_tasks.py
git commit -m "feat: write chunk vectors to pgvector instead of Qdrant

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 6: Rewrite RetrievalService — pgvector + tsvector + RRF fusion

**Files:**
- Modify: `backend/services/conversation/rag_service.py`

- [ ] **Step 1: Remove Qdrant imports, add SQL imports**

In `backend/services/conversation/rag_service.py`:

Remove:
```python
from ..knowledge import VectorStoreService
```

Remove the Qdrant SparseVector import (line 76-78 in current code).

Add:
```python
from sqlalchemy import text, func
```

- [ ] **Step 2: Remove VectorStoreService from RetrievalService.__init__**

In `RetrievalService.__init__`, remove:
```python
self.vector_store = VectorStoreService()
```

- [ ] **Step 3: Add RRF fusion and hybrid search methods**

Add to `RetrievalService` class:

```python
    RRF_K = 60

    def _rrf_fusion(
        self,
        dense_results: List[Dict[str, Any]],
        sparse_results: List[Dict[str, Any]],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """Fuse dense and sparse ranked results using Reciprocal Rank Fusion."""
        scores: Dict[str, float] = {}
        docs: Dict[str, Dict[str, Any]] = {}

        for rank, item in enumerate(dense_results, start=1):
            chunk_id = item["id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (self.RRF_K + rank)
            docs[chunk_id] = item

        for rank, item in enumerate(sparse_results, start=1):
            chunk_id = item["id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (self.RRF_K + rank)
            if chunk_id not in docs:
                docs[chunk_id] = item

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [
            {**docs[chunk_id], "score": rrf_score}
            for chunk_id, rrf_score in ranked[:top_k]
        ]

    async def _dense_search(
        self,
        db: AsyncSession,
        query_vector: List[float],
        kb_ids: List[str],
        doc_ids: List[str] | None,
        score_threshold: float,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """Dense vector search via pgvector cosine distance."""
        query = select(
            DocumentChunk.id,
            DocumentChunk.content,
            DocumentChunk.document_id,
            DocumentChunk.kb_id,
            (1 - DocumentChunk.embedding.cosine_distance(query_vector)).label("score"),
        ).where(
            DocumentChunk.embedding.isnot(None),
            DocumentChunk.kb_id.in_(kb_ids),
        )

        if doc_ids:
            query = query.where(DocumentChunk.document_id.in_(doc_ids))

        cos_similarity = 1 - score_threshold
        query = query.where(
            DocumentChunk.embedding.cosine_distance(query_vector) < (1 - cos_similarity + 1e-8)
        ).order_by(
            DocumentChunk.embedding.cosine_distance(query_vector)
        ).limit(limit)

        result = await db.execute(query)
        return [
            {
                "id": row.id,
                "content": row.content,
                "document_id": row.document_id,
                "kb_id": row.kb_id,
                "score": row.score,
            }
            for row in result
        ]

    async def _sparse_search(
        self,
        db: AsyncSession,
        query_tokens: str,
        kb_ids: List[str],
        doc_ids: List[str] | None,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """Sparse lexical search via tsvector GIN index."""
        tsquery = func.plainto_tsquery(text("'simple'"), query_tokens)
        rank = func.ts_rank(
            func.to_tsvector(text("'simple'"), DocumentChunk.tsvector_content),
            tsquery,
        )

        query = select(
            DocumentChunk.id,
            DocumentChunk.content,
            DocumentChunk.document_id,
            DocumentChunk.kb_id,
            rank.label("score"),
        ).where(
            func.to_tsvector(text("'simple'"), DocumentChunk.tsvector_content).match(
                tsquery, postgresql_regconfig=text("'simple'")
            ),
            DocumentChunk.kb_id.in_(kb_ids),
        )

        if doc_ids:
            query = query.where(DocumentChunk.document_id.in_(doc_ids))

        query = query.order_by(rank.desc()).limit(limit)

        result = await db.execute(query)
        return [
            {
                "id": row.id,
                "content": row.content,
                "document_id": row.document_id,
                "kb_id": row.kb_id,
                "score": row.score,
            }
            for row in result
        ]
```

Required imports to add at top:
```python
from sqlalchemy import text, func
from models import DocumentChunk
```

- [ ] **Step 4: Rewrite retrieve method**

Replace the `retrieve` method body:

```python
    async def retrieve(
        self,
        db: AsyncSession,
        question: str,
        kb_ids: List[str] = None,
        doc_ids: List[str] = None,
        top_k: int = 5,
        score_threshold: float = 0.5,
    ) -> List[RetrievalResult]:
        """Core retrieval: embed → dense + sparse search → RRF fusion → rerank"""
        query_vector = await self.embedding_service.embed_dense([question])
        query_tokens = self.embedding_service.query_to_tsquery(question)

        if not kb_ids and not doc_ids:
            kb_ids = [await self._get_default_kb_id(db)]

        candidate_limit = self.DEFAULT_RERANK_CANDIDATES

        # Run dense and sparse searches concurrently
        dense_results, sparse_results = await asyncio.gather(
            self._dense_search(db, query_vector[0], kb_ids, doc_ids, score_threshold, candidate_limit),
            self._sparse_search(db, query_tokens, kb_ids, doc_ids, candidate_limit),
        )

        # RRF fusion
        search_results = self._rrf_fusion(dense_results, sparse_results, candidate_limit)

        if search_results:
            rerank_service = RerankService()
            doc_contents = [r["content"] for r in search_results]
            rerank_results = await rerank_service.rerank(
                query=question,
                documents=doc_contents,
                top_k=top_k,
            )
            if rerank_results:
                top_indices = [r["index"] for r in rerank_results]
                search_results = [search_results[i] for i in top_indices]
                for i, item in enumerate(search_results):
                    item["rerank_score"] = rerank_results[i]["relevance_score"]

        references = []
        for result in search_results:
            references.append(
                RetrievalResult(
                    chunk_id=result["id"],
                    content=result["content"],
                    document_id=result["document_id"],
                    document_name="",  # No longer in search results; load from DB if needed
                    score=result.get("rerank_score", result["score"]),
                    metadata={
                        "kb_id": result["kb_id"],
                    },
                )
            )

        log.info(f"[RAG召回] question='{question[:80]}...' 召回数={len(references)}")
        for i, ref in enumerate(references, 1):
            log.info(
                f"  [{i}] score={ref.score:.4f} content='{ref.content[:100]}...'"
            )

        return references
```

Add `import asyncio` at top of file.

Note: `document_name` is lost in the current search result. To preserve it, we can either add it to the SELECT or do a follow-up lookup. The simplest fix: save `document_name` into the chunk row itself during processing (Task 5 already saves it in the payload conceptually; actually it wasn't saving to PG). Let's handle this cleanly — since `DocumentChunk` doesn't have a `document_name` column, we'll do a lightweight lookup.

Actually, looking at the current code more carefully, the `document_name` comes from the Qdrant payload, not the PG chunk row. The simplest approach: add `document_name` as a column on `DocumentChunk`, or just leave it empty and let the caller resolve it. For now, passing empty string is acceptable since `RetrievalResult.document_name` is used mainly for logging. The frontend can resolve document names from the `document_id`.

- [ ] **Step 5: Verify syntax and imports**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "import py_compile; py_compile.compile('services/conversation/rag_service.py', doraise=True); print('Syntax OK')"`

- [ ] **Step 6: Commit**

```bash
git add backend/services/conversation/rag_service.py
git commit -m "feat: replace Qdrant hybrid search with pgvector + tsvector + RRF fusion

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 7: Clean up DocumentService — remove Qdrant retrieve_by_ids

**Files:**
- Modify: `backend/services/knowledge/document_service.py`

- [ ] **Step 1: Rewrite get_chunks — content is now in PG, not Qdrant**

Replace `get_chunks` method (lines 168-196):

```python
    @classmethod
    async def get_chunks(
        cls, db: AsyncSession, doc_id: str, skip: int = 0, limit: int = 100
    ) -> List[DocumentChunk]:
        """Get document chunks. Content is stored directly in the chunk row."""
        result = await db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc_id)
            .order_by(DocumentChunk.chunk_index)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()
```

Remove the Qdrant `retrieve_by_ids` lookup block (lines 183-195 in current code). Content is now in the `content` column directly.

- [ ] **Step 2: Verify**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "import py_compile; py_compile.compile('services/knowledge/document_service.py', doraise=True); print('Syntax OK')"`

- [ ] **Step 3: Commit**

```bash
git add backend/services/knowledge/document_service.py
git commit -m "feat: remove Qdrant retrieve_by_ids from DocumentService.get_chunks

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 8: Clean up KnowledgeBaseService — remove Qdrant vector deletion

**Files:**
- Modify: `backend/services/knowledge/knowledge_base_service.py`

- [ ] **Step 1: Remove Qdrant deletion from delete_kb**

In `delete_kb` method (lines 86-89), remove these lines:

```python
        # Delete vectors from Qdrant first (before DB cascade removes chunks)
        from services.knowledge.vector_store_service import VectorStoreService
        vector_store = VectorStoreService()
        vector_store.delete_vectors_by_kb_id(kb_id)
```

The method becomes:
```python
    @classmethod
    async def delete_kb(cls, db: AsyncSession, kb_id: str, user_id: str) -> bool:
        """Delete knowledge base."""
        kb = await cls.get_kb_by_id(db, kb_id)
        if not kb:
            raise NotFoundError("Knowledge base not found")

        # Check permission
        if kb.owner_id != user_id:
            raise AuthorizationError("Permission denied")

        await db.delete(kb)
        await db.commit()

        log.info(f"Deleted knowledge base: {kb_id}")
        return True
```

PG foreign key cascade (`ondelete="CASCADE"`) handles deleting all chunks automatically.

- [ ] **Step 2: Commit**

```bash
git add backend/services/knowledge/knowledge_base_service.py
git commit -m "feat: remove Qdrant vector deletion from KnowledgeBaseService

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 9: Clean up API routes — remove Qdrant calls from document delete

**Files:**
- Modify: `backend/api/v1/document.py`

- [ ] **Step 1: Remove Qdrant vector deletion from delete endpoint**

In the `delete_document` function (lines 198-215), remove lines 206-209:

```python
        # Delete vectors from Qdrant first (before DB cascade removes chunks)
        from services.knowledge import VectorStoreService
        vector_store = VectorStoreService()
        vector_store.delete_vectors_by_document_id(doc_id)
```

The function becomes:
```python
@router.delete("/{doc_id}")
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Delete document."""
    try:
        await DocumentService.delete_document(db, doc_id)
        return {"success": True, "message": "Document deleted"}
    except NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
```

- [ ] **Step 2: Update the docstring in process_document**

Line 111: Change `"Qdrant"` to `"pgvector"`:
```python
    """Process document: extract text, chunk, embed and store in pgvector."""
```

- [ ] **Step 3: Commit**

```bash
git add backend/api/v1/document.py
git commit -m "feat: remove Qdrant calls from document API routes

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 10: Delete VectorStoreService, update service exports

**Files:**
- Delete: `backend/services/knowledge/vector_store_service.py`
- Modify: `backend/services/knowledge/__init__.py`
- Modify: `backend/services/__init__.py`

- [ ] **Step 1: Delete VectorStoreService file**

```bash
rm backend/services/knowledge/vector_store_service.py
```

- [ ] **Step 2: Update knowledge/__init__.py**

Replace `backend/services/knowledge/__init__.py`:

```python
"""Knowledge base services."""
from .knowledge_base_service import KnowledgeBaseService
from .document_service import DocumentService

__all__ = ["KnowledgeBaseService", "DocumentService"]
```

- [ ] **Step 3: Update services/__init__.py**

In `backend/services/__init__.py`, remove the `VectorStoreService` import line and export:

Line 3 changes from:
```python
from .knowledge import KnowledgeBaseService, DocumentService, VectorStoreService
```
to:
```python
from .knowledge import KnowledgeBaseService, DocumentService
```

Remove `"VectorStoreService"` from `__all__`.

- [ ] **Step 4: Verify no remaining imports of VectorStoreService**

Run: `cd backend && grep -r "VectorStoreService" --include="*.py" .`
Expected: no results (empty)

- [ ] **Step 5: Commit**

```bash
git add backend/services/knowledge/__init__.py backend/services/__init__.py backend/services/knowledge/vector_store_service.py
git commit -m "feat: delete VectorStoreService, update exports

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 11: Remove reconcile task + delete_document_vectors task, update worker

**Files:**
- Modify: `backend/core/document_tasks.py`
- Modify: `backend/core/worker.py`

- [ ] **Step 1: Delete reconcile_document_vectors function**

Remove `reconcile_document_vectors` function entirely from `document_tasks.py` (lines 68-114). This task existed solely because PG and Qdrant got out of sync — with a single PG table, it's unnecessary.

- [ ] **Step 2: Delete delete_document_vectors_task function**

Remove `delete_document_vectors_task` function from `document_tasks.py` (lines 117-127). PG cascade handles deletion now.

- [ ] **Step 3: Update worker.py**

In `backend/core/worker.py`:

Remove imports of deleted functions:
```python
from core.document_tasks import process_document_task
```

Remove `delete_document_vectors_task` and `reconcile_document_vectors` from `functions` list:
```python
    functions = [
        process_document_task,
    ]
```

Remove the `cron_jobs` entry (line 36):
```python
    cron_jobs = []
```

- [ ] **Step 4: Commit**

```bash
git add backend/core/document_tasks.py backend/core/worker.py
git commit -m "feat: remove reconcile and delete-vectors tasks (unnecessary with pgvector)

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 12: Update and add tests

**Files:**
- Create: `backend/tests/test_vector_ops.py`
- Modify: `backend/tests/test_rag.py`

- [ ] **Step 1: Create unit tests for RRF fusion and tsvector helpers**

Create `backend/tests/test_vector_ops.py`:

```python
"""Unit tests for vector operations: jieba→tsvector, RRF fusion."""
import pytest
from services.llm.embedding_service import EmbeddingService
from services.conversation.rag_service import RetrievalService


class TestTsvectorHelpers:
    """Test jieba→tsvector tokenization."""

    def setup_method(self):
        self.es = EmbeddingService()

    def test_tokenize_chinese(self):
        tokens = self.es.tokenize_for_tsvector("什么是人工智能")
        assert len(tokens) > 0
        assert "人工智能" in tokens
        # Single chars should be filtered out
        assert "  " not in tokens

    def test_tokenize_empty(self):
        tokens = self.es.tokenize_for_tsvector("")
        assert tokens == ""

    def test_query_to_tsquery(self):
        result = self.es.query_to_tsquery("机器学习是什么")
        assert len(result) > 0
        assert "机器学习" in result


class TestRRFFusion:
    """Test RRF fusion algorithm."""

    def setup_method(self):
        self.rs = RetrievalService()

    def test_rrf_combines_rankings(self):
        dense = [
            {"id": "a", "content": "aaa", "score": 0.9},
            {"id": "b", "content": "bbb", "score": 0.7},
        ]
        sparse = [
            {"id": "b", "content": "bbb", "score": 0.8},
            {"id": "c", "content": "ccc", "score": 0.6},
        ]
        result = self.rs._rrf_fusion(dense, sparse, top_k=3)
        assert len(result) == 3
        # "b" appears in both → should rank highest
        assert result[0]["id"] == "b"

    def test_rrf_single_channel(self):
        dense = [{"id": "a", "content": "aaa", "score": 0.9}]
        result = self.rs._rrf_fusion(dense, [], top_k=1)
        assert len(result) == 1
        assert result[0]["id"] == "a"

    def test_rrf_respects_top_k(self):
        dense = [
            {"id": str(i), "content": f"c{i}", "score": 1.0 - i * 0.1}
            for i in range(10)
        ]
        sparse = [
            {"id": str(i + 5), "content": f"c{i+5}", "score": 0.5 - i * 0.1}
            for i in range(10)
        ]
        result = self.rs._rrf_fusion(dense, sparse, top_k=5)
        assert len(result) == 5
```

- [ ] **Step 2: Run new tests**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -m pytest tests/test_vector_ops.py -v`
Expected: all tests PASS

- [ ] **Step 3: Update test_rag.py**

Review `backend/tests/test_rag.py` — the existing tests (`test_rewrite_question`, `test_identify_intent`) don't directly interact with Qdrant (they test API endpoints that go through LLM). If they use `httpx` mocking, they should still work. Run them to confirm.

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -m pytest tests/test_rag.py -v`
If tests fail due to Qdrant references in the app, update mock targets.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/test_vector_ops.py backend/tests/test_rag.py
git commit -m "test: add RRF fusion and tsvector unit tests

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 13: Run database migration and verify

**Files:**
- Run: migration SQL

- [ ] **Step 1: Run migration on development database**

```bash
psql -U postgres -d assistant_agent -f backend/migrations/001_pgvector.sql
```
Expected: `ALTER TABLE`, `CREATE INDEX` — no errors

- [ ] **Step 2: Verify pgvector extension is enabled**

```bash
psql -U postgres -d assistant_agent -c "SELECT * FROM pg_extension WHERE extname = 'vector';"
```
Expected: one row

- [ ] **Step 3: Verify new columns exist**

```bash
psql -U postgres -d assistant_agent -c "\d document_chunks"
```
Expected: shows `embedding`, `tsvector_content` columns, no `vector_id` column

- [ ] **Step 4: Verify HNSW index exists**

```bash
psql -U postgres -d assistant_agent -c "\di idx_chunks_embedding"
```
Expected: shows index details

- [ ] **Step 5: Start backend and verify health**

```bash
cd backend && D:\conda\envs\assistant-agent\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8001 &
sleep 3
curl http://localhost:8001/health
```
Expected: `{"status": "healthy", ...}`

- [ ] **Step 6: Re-process existing documents (if any)**

For any documents that were previously "completed" (vectors in Qdrant), re-trigger processing:

```bash
psql -U postgres -d assistant_agent -c "UPDATE documents SET status = 'pending' WHERE status = 'completed';"
```

Then restart the worker: `cd backend && D:\conda\envs\assistant-agent\python.exe -m arq core.worker.WorkerSettings`

Documents will be re-processed from files and vectors written to pgvector.

- [ ] **Step 7: Commit final migration notes**

```bash
git add -A
git commit -m "chore: run pgvector migration, verify schema

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 14: Full integration smoke test

- [ ] **Step 1: Upload a test document**

```bash
echo "人工智能是计算机科学的一个分支，它企图了解智能的实质，并生产出一种新的能以人类智能相似的方式做出反应的智能机器。" > /tmp/test_ai.txt

curl -X POST http://localhost:8001/api/v1/documents/upload \
  -H "Authorization: Bearer $(curl -s -X POST http://localhost:8001/api/v1/auth/login -d 'username=guest&password=guest' | python -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')" \
  -F "kb_id=<KB_ID>" \
  -F "file=@/tmp/test_ai.txt"
```

- [ ] **Step 2: Trigger processing and wait**

```bash
curl -X POST "http://localhost:8001/api/v1/documents/<DOC_ID>/process" \
  -H "Authorization: Bearer <TOKEN>"
```

Wait for worker to complete. Check status:
```bash
curl "http://localhost:8001/api/v1/documents/<DOC_ID>/status" \
  -H "Authorization: Bearer <TOKEN>"
```
Expected: `{"status": "completed"}`

- [ ] **Step 3: Verify vectors in PG**

```bash
psql -U postgres -d assistant_agent -c "SELECT id, chunk_index, length(content) as content_len, embedding IS NOT NULL as has_vector, length(tsvector_content) as tsvec_len FROM document_chunks ORDER BY chunk_index LIMIT 5;"
```
Expected: all rows show `has_vector = true`, `tsvec_len > 0`, `content_len > 0`

- [ ] **Step 4: Test RAG query**

```bash
curl -X POST http://localhost:8001/api/v1/rag/query \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"question": "什么是人工智能"}'
```
Expected: returns answer with references

- [ ] **Step 5: Verify search uses pgvector**

Check backend logs for:
```
[RAG召回] question='什么是人工智能...' 召回数=N
```
No Qdrant-related logs should appear.

---

### Cleanup Checklist (after verification)

- [ ] Stop Qdrant container: `docker stop assistant-qdrant && docker rm assistant-qdrant`
- [ ] Remove Qdrant data volume: `docker volume rm assistant-agent_qdrant_data` (or `rm -rf qdrant_data/`)
- [ ] Remove `qdrant-client` from Python env: `pip uninstall qdrant-client`
