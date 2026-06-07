# pg_search BM25 关键词检索替换

**Date:** 2026-06-07
**Status:** approved

## 目标

将 `RetrievalService._sparse_search` 从 PostgreSQL 原生 `tsvector` + `ts_rank` 替换为 ParadeDB `pg_search` 的 BM25 检索，提升关键词检索的相关性排序质量。

## 范围

- 仅替换 sparse 检索层，dense search / RRF 融合 / rerank 不变
- `RetrievalResult` schema 不变，对调用方透明

## 变更

### 1. Docker 镜像

`docker-compose.yml`:

```
- image: pgvector/pgvector:pg15
+ image: paradedb/paradedb:pg15
```

ParadeDB 镜像已内置 pgvector，现有向量检索不受影响。

### 2. BM25 索引

在 `init_db()` 中 `Base.metadata.create_all` 之后执行：

```sql
CREATE INDEX IF NOT EXISTS idx_chunks_bm25
  ON document_chunks USING bm25 (id, content, kb_id, document_id)
  WITH (key_field = 'id');
```

### 3. RetrievalService._sparse_search 重写

`backend/knowledge/retrieval.py`:

- 签名从 `(db, query_tokens, kb_ids, doc_ids, limit)` 改为 `(db, query_text, kb_ids, doc_ids, limit)`
- 使用 pg_search `@@@` 运算符 + `paradedb.score()` 替代 tsvector 全文搜索
- 查询用户原始问题文本，不预分词

### 4. RetrievalService.retrieve 微调

删除 `query_to_tsquery` 调用，直接传 `question` 给 `_sparse_search`。

### 5. EmbeddingService 清理

移除 `tokenize_for_tsvector()` 和 `query_to_tsquery()` 方法（需先确认无其他调用方）。

### 6. DocumentChunk.tsvector_content

暂时保留列不删除，后续单独清理。

## 不变

| 组件 | 说明 |
|------|------|
| `_dense_search` | pgvector cosine distance，不变 |
| `_rrf_fusion` | RRF K=60，不变（仅用 rank 不依赖 score 绝对值） |
| `RerankService` | BGE-reranker via SiliconFlow API，不变 |
| `_rag_retrieve` | 工具接口，返回 `RetrievalResult` 不变 |
| `AgentRuntime` | 调用路径不变 |

## 风险

- BM25 对中文默认单字切分，精确率可能略降，但 RRF + rerank 阶段会修正
- ParadeDB 镜像体积约 500MB，首次拉取需几分钟
