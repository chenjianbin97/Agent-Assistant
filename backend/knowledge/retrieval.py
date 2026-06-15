"""
RetrievalService - 纯检索服务

职责：嵌入 → 混合搜索 → 重排 → 格式化
不包含任何流程编排、工具调用或 buffer 持久化逻辑。
"""
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import desc, func, select, text
from llm.embedding import EmbeddingService
from llm.rerank import RerankService
from schemas import RetrievalResult
from models import KnowledgeBase
from models import DocumentChunk
from core.logging import log
import asyncio


class RetrievalService:
    """纯检索服务。"""

    DEFAULT_RERANK_CANDIDATES = 20
    DEFAULT_TOP_K = 5
    VECTOR_SCORE_THRESHOLD = 0.35
    RRF_K = 60

    def __init__(self):
        self.embedding_service = EmbeddingService()

    async def _get_default_kb_id(self, db: AsyncSession) -> str:
        """自动获取默认知识库ID。如果只有一个活跃知识库则使用它。"""
        result = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.status == "active")
        )
        kbs = result.scalars().all()

        if not kbs:
            raise ValueError("没有找到活跃的知识库")

        if len(kbs) == 1:
            kb_id = kbs[0].id
            log.info(f"[RAG] 使用唯一活跃知识库: {kb_id}")
            return kb_id

        kb_id = kbs[0].id
        log.warning(f"[RAG] 发现多个活跃知识库，使用第一个: {kb_id}")
        return kb_id

    def _rrf_fusion(
        self,
        dense_results,
        sparse_results,
        top_k,
    ):
        """Fuse dense and sparse ranked results using Reciprocal Rank Fusion."""
        scores = {}
        docs = {}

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
        db,
        query_vector,
        kb_ids,
        doc_ids,
        score_threshold,
        limit,
    ):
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

        query = query.where(
            DocumentChunk.embedding.cosine_distance(query_vector) <= 1.0 - score_threshold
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
        db,
        query_text: str,
        kb_ids,
        doc_ids,
        limit,
    ):
        """Keyword search via PostgreSQL tsvector with jieba tokenization.

        Uses pre-tokenized jieba text stored in tsvector_content column.
        """
        from .document_tasks import DocumentProcessor
        # Tokenize query with jieba (same as stored tsvector_content)
        tokens = self.embedding_service.tokenize_for_tsvector(query_text)
        if not tokens.strip():
            return []

        query = select(
            DocumentChunk.id,
            DocumentChunk.content,
            DocumentChunk.document_id,
            DocumentChunk.kb_id,
            func.ts_rank_cd(
                func.to_tsvector(text("'simple'"), DocumentChunk.tsvector_content),
                func.plainto_tsquery(text("'simple'"), tokens),
            ).label("score"),
        ).where(
            DocumentChunk.tsvector_content.isnot(None),
            func.to_tsvector(text("'simple'"), DocumentChunk.tsvector_content).op("@@")(
                func.plainto_tsquery(text("'simple'"), tokens)
            ),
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

    async def retrieve(
        self,
        db: AsyncSession,
        question: str,
        kb_ids: List[str] = None,
        doc_ids: List[str] = None,
        top_k: int = 5,
        score_threshold: float = 0.35,
    ) -> List[RetrievalResult]:
        """Core retrieval: embed -> dense + sparse search -> RRF fusion -> rerank"""
        query_vector = await self.embedding_service.embed_dense([question])

        if not kb_ids and not doc_ids:
            kb_ids = [await self._get_default_kb_id(db)]

        candidate_limit = self.DEFAULT_RERANK_CANDIDATES

        # Run dense (pgvector) and sparse (tsvector) searches concurrently
        dense_results, sparse_results = await asyncio.gather(
            self._dense_search(db, query_vector[0], kb_ids, doc_ids, score_threshold, candidate_limit),
            self._sparse_search(db, question, kb_ids, doc_ids, candidate_limit),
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
                    document_name="",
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

    def _build_context(self, references: List[RetrievalResult]) -> str:
        """Build context from references."""
        if not references:
            return ""

        context_parts = []
        for i, ref in enumerate(references, start=1):
            context_parts.append(f"[{i}] {ref.content}")

        return "\n\n".join(context_parts)
