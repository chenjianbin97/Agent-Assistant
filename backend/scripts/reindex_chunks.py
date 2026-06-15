"""Re-embed all chunks with bge-m3 (dense + sparse)."""
import asyncio, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.database import AsyncSessionLocal
from llm.embedding import EmbeddingService
from sqlalchemy import select, update
from models import DocumentChunk
from pgvector import SparseVector

BATCH_SIZE = 10

async def main():
    svc = EmbeddingService()
    print(f"Model: {svc.dense_model}")
    print(f"Batch size: {BATCH_SIZE}")

    async with AsyncSessionLocal() as db:
        r = await db.execute(
            select(DocumentChunk.id, DocumentChunk.content)
            .where(DocumentChunk.content.isnot(None))
        )
        chunks = r.all()
        total = len(chunks)
        print(f"Total chunks: {total}\n")

    t0 = time.perf_counter()
    done = 0

    for i in range(0, total, BATCH_SIZE):
        batch = chunks[i:i + BATCH_SIZE]
        ids = [c.id for c in batch]
        texts = [c.content for c in batch]

        results = await svc.embed_sparse_dense(texts)

        async with AsyncSessionLocal() as db:
            for j, chunk_id in enumerate(ids):
                r = results[j]
                sparse = r["sparse"]
                sparse_value = SparseVector(sparse, 250000) if sparse else None
                await db.execute(
                    update(DocumentChunk)
                    .where(DocumentChunk.id == chunk_id)
                    .values(
                        embedding=r["dense"],
                        embedding_sparse=sparse_value,
                    )
                )
            await db.commit()

        done += len(batch)
        elapsed = time.perf_counter() - t0
        pct = done / total * 100
        speed = done / elapsed
        eta = (total - done) / speed if speed > 0 else 0
        print(f"  [{done}/{total} {pct:.0f}%] {elapsed:.1f}s elapsed, ETA {eta:.0f}s")

    elapsed = time.perf_counter() - t0
    print(f"\nDone: {total} chunks in {elapsed:.1f}s ({total/elapsed:.1f} chunks/s)")

    # Verify sparse coverage
    async with AsyncSessionLocal() as db:
        r = await db.execute(
            select(DocumentChunk.embedding_sparse.isnot(None))
        )
        has_sparse = sum(1 for row in r if row[0])
        print(f"Sparse coverage: {has_sparse}/{total} chunks ({has_sparse/total*100:.0f}%)")

if __name__ == "__main__":
    asyncio.run(main())
