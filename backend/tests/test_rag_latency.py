"""
RAG Retrieval Latency Test — Stage-by-stage breakdown
"""
import asyncio
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.database import AsyncSessionLocal
from knowledge.retrieval import RetrievalService
from llm.embedding import EmbeddingService
from sqlalchemy import select, func
from models import DocumentChunk

TEST_QUERIES = [
    "公司报销流程是什么",
    "员工请假需要什么步骤",
    "绩效考核标准",
    "年假怎么申请",
    "差旅费报销标准",
]

async def profile_stages():
    print("=" * 70)
    print("RAG Retrieval Latency Test — Stage-by-stage")
    print("=" * 70)

    service = RetrievalService()
    embed_svc = EmbeddingService()

    # Get kb_ids for search
    async with AsyncSessionLocal() as db:
        r = await db.execute(select(func.count()).select_from(DocumentChunk))
        total = r.scalar()
        r2 = await db.execute(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.embedding.isnot(None)))
        embedded = r2.scalar()
        kb_id = await service._get_default_kb_id(db)
        kb_ids = [kb_id]
        print(f"Data: {total} chunks, {embedded} with embeddings")
        print(f"KB ID: {kb_id}\n")

    all_results = []
    for i, query in enumerate(TEST_QUERIES, 1):
        print(f"[{i}] Query: \"{query}\"")
        print(f"{'-' * 50}")

        # Stage 1: Embedding
        t0 = time.perf_counter()
        query_vector = await embed_svc.embed_dense([query])
        t_embed = (time.perf_counter() - t0) * 1000
        print(f"  Embedding:              {t_embed:>7.0f}ms")

        async with AsyncSessionLocal() as db:
            # Stage 2: Dense search
            t0 = time.perf_counter()
            dense_results = await service._dense_search(
                db, query_vector[0], kb_ids, None, 0.0, service.DEFAULT_RERANK_CANDIDATES
            )
            t_dense = (time.perf_counter() - t0) * 1000
            print(f"  Dense search (cos>=0):  {t_dense:>7.0f}ms -> {len(dense_results)} hits")

            # Stage 3: Sparse search
            t0 = time.perf_counter()
            sparse_results = await service._sparse_search(
                db, query, kb_ids, None, service.DEFAULT_RERANK_CANDIDATES
            )
            t_sparse = (time.perf_counter() - t0) * 1000
            print(f"  Sparse search (BM25):   {t_sparse:>7.0f}ms -> {len(sparse_results)} hits")

            # Stage 4: RRF fusion
            t0 = time.perf_counter()
            fused = service._rrf_fusion(dense_results, sparse_results, service.DEFAULT_RERANK_CANDIDATES)
            t_fuse = (time.perf_counter() - t0) * 1000
            print(f"  RRF fusion:            {t_fuse:>7.0f}ms -> {len(fused)} merged")

        # Stage 5: Rerank
        t_rerank = 0
        reranked = 0
        if fused:
            from llm.rerank import RerankService
            t0 = time.perf_counter()
            rerank_svc = RerankService()
            doc_contents = [r["content"] for r in fused]
            rerank_results = await rerank_svc.rerank(query=query, documents=doc_contents, top_k=5)
            t_rerank = (time.perf_counter() - t0) * 1000
            reranked = len(rerank_results) if rerank_results else 0
            print(f"  Rerank:                {t_rerank:>7.0f}ms -> {reranked} results")
        else:
            print(f"  Rerank:                 skipped (no candidates)")

        total_t = t_embed + t_dense + t_sparse + t_fuse + t_rerank
        all_results.append({
            "embed": t_embed, "dense": t_dense, "sparse": t_sparse,
            "fuse": t_fuse, "rerank": t_rerank, "total": total_t,
            "hits": len(fused), "final": reranked or len(fused),
        })
        print(f"  {'-' * 50}")
        print(f"  TOTAL: {total_t:.0f}ms | Final results: {reranked or len(fused)}")
        print()

    # Summary
    print("=" * 70)
    print("Summary")
    print("=" * 70)
    embeds = [r["embed"] for r in all_results]
    denses = [r["dense"] for r in all_results]
    sparses = [r["sparse"] for r in all_results]
    fuses = [r["fuse"] for r in all_results]
    reranks = [r["rerank"] for r in all_results]
    totals = [r["total"] for r in all_results]

    print(f"  {'Stage':<25} {'Avg':>6}  {'Min':>6}  {'Max':>6}  {'Pct':>6}")
    print(f"  {'-' * 55}")
    for name, values in [
        ("Embedding (API)", embeds),
        ("Dense search (pgvector)", denses),
        ("Sparse search (BM25)", sparses),
        ("RRF fusion", fuses),
        ("Rerank (API)", reranks),
        ("TOTAL", totals),
    ]:
        avg = sum(values) / len(values)
        overall_avg = sum(totals) / len(totals)
        pct = (avg / overall_avg * 100) if name != "TOTAL" else 100
        print(f"  {name:<25} {avg:>5.0f}ms {min(values):>5.0f}ms {max(values):>5.0f}ms {pct:>5.0f}%")

    if len(totals) > 1:
        steady = sum(totals[1:]) / len(totals[1:])
        print(f"\n  Steady avg (excl 1st): {steady:.0f}ms")

if __name__ == "__main__":
    asyncio.run(profile_stages())
