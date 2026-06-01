# Qdrant → pgvector 向量数据库迁移设计

**日期**: 2026-05-29  
**动机**: 统一数据存储到 PostgreSQL，利用单表事务消除 PG/Qdrant 双系统之间的数据不一致问题，降低运维复杂度

## 1. 目标

将向量存储从 Qdrant 迁移到 pgvector，dense vector 存为 pgvector `vector` 类型，sparse（词法检索）用 jieba + tsvector 在应用层实现，混合检索用应用层 RRF 融合。删除 Qdrant 服务、VectorStoreService、对账任务，所有数据回到 PostgreSQL 单一事务域。

## 2. Schema 变更

`document_chunks` 表变更：

- `content` TEXT — 从 NULL 恢复为存实际分块文本（之前在 Qdrant payload）
- `embedding` vector(1024) — 新增，dense 向量
- `tsvector_content` tsvector — 新增，jieba 分词后的全文检索向量
- `vector_id` — 删除此列（Qdrant point ID，不再需要）

索引：

```sql
-- Dense vector HNSW 索引
CREATE INDEX idx_chunks_embedding ON document_chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 200);

-- 全文检索 GIN 索引
CREATE INDEX idx_chunks_tsvector ON document_chunks
  USING GIN (tsvector_content);
```

## 3. Service 层改造

### 删除

- `backend/services/knowledge/vector_store_service.py` — 整个文件，Qdrant 封装
- `backend/services/knowledge/reconcile_document_vectors` — 对账任务，不再需要
- `config.py` 中 `qdrant_host`/`qdrant_port`/`qdrant_collection` 配置项
- `.env` / `.env.example` 中对应配置
- `docker-compose.yml` 中 `qdrant` 服务 + `qdrant_data` volume
- `requirements.txt` 中 `qdrant-client`

### 改造

**`DocumentProcessor._embed_and_store`** — 当前调用 `vector_store.add_vectors()` 写 Qdrant。改为 SQLAlchemy：在写入 chunk 行时直接填充 `content`、`embedding`、`tsvector_content` 列，与其他 `DocumentChunk` 字段在同一事务中提交。

**`RetrievalService.retrieve`** — 当前调用 `vector_store.hybrid_search()`，返回 Qdrant 结果。改为执行两条 SQL（dense + tsvector 并行查询），应用层 RRF 融合后送 rerank。

**`KnowledgeBaseService.delete_kb`** — 删除 `vector_store.delete_vectors_by_kb_id()` 调用，依赖 PG cascade 删除即可。

**`DocumentService.get_chunks`** — 删除 `vector_store.retrieve_by_ids()` 调用，`content` 列已有内容，直接读取即可。

**`DocumentService.delete_document`** — 删除向量清理调用（`document_tasks.py:delete_document_vectors_task`）。

## 4. 混合检索 + RRF 融合

在 `RetrievalService` 应用层实现，替代 Qdrant 的 `Prefetch + FusionQuery(Fusion.RRF)`。

### Dense 检索 (pgvector)

```sql
SELECT id, content, document_id, document_name, kb_id,
       1 - (embedding <=> :query_vector) AS score
FROM document_chunks
WHERE kb_id = ANY(:kb_ids)
ORDER BY embedding <=> :query_vector
LIMIT 40
```

### Sparse 检索 (tsvector)

用户问题 → jieba.cut() → 去停用词 → 空格拼接 → `plainto_tsquery('simple', ...)`

```sql
SELECT id, content, document_id, document_name, kb_id,
       ts_rank(tsvector_content, plainto_tsquery('simple', :jieba_query)) AS score
FROM document_chunks
WHERE kb_id = ANY(:kb_ids)
  AND tsvector_content @@ plainto_tsquery('simple', :jieba_query)
ORDER BY score DESC
LIMIT 40
```

### RRF 融合 (k=60)

```
RRF_score(chunk) = 1/(60 + rank_dense) + 1/(60 + rank_sparse)
```

两路结果按 RRF 分数合并排序，取 top-20 送 RerankService，最终返回 top-5。

## 5. 降级策略

- tsquery 无匹配结果 → 只用 dense 排名结果
- embedding API 调用失败 → 只用 tsvector 排名结果
- 两路都失败 → 返回空结果，不抛异常

## 6. Docker 变更

- 删除 `qdrant` 服务定义
- 删除 `qdrant_data` volume
- `worker` 服务删除 Qdrant 环境变量和 depends_on

## 7. 配置清理

删除的配置项（`.env` / `config.py`）：

- `QDRANT_HOST`
- `QDRANT_PORT`
- `QDRANT_COLLECTION`

## 8. 测试

| 测试 | 内容 |
|------|------|
| `test_vector_ops.py` (新) | jieba→tsvector 构建、RRF 融合算法单元测试 |
| `test_rag.py` (改造) | 更新为 pgvector 检索路径 |
| 集成测试 | 上传文档 → 分块 → embedding → 检索 → 生成 全链路 |

## 9. 迁移步骤

1. 新增 Alembic migration：`document_chunks` 加 `embedding vector(1024)`、`tsvector_content tsvector`，恢复 `content TEXT`
2. 改造 `DocumentProcessor`：chunk 写入时填充新列
3. 改造 `RetrievalService`：应用层 RRF 融合
4. 改造 `DocumentService`/`KnowledgeBaseService`：删除 Qdrant 调用
5. 删除 `VectorStoreService`、`reconcile_document_vectors`、Qdrant 配置
6. 更新 `docker-compose.yml`，删除 qdrant 服务
7. 已有向量数据通过 re-processing 文档重新生成（状态置回 pending）
