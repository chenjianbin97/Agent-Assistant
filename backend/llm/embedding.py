"""
Embedding service for text vectorization.
- Dense vectors via SiliconFlow API (OpenAI-compatible).
- Sparse vectors via local jieba + feature hashing.
"""
import asyncio
import hashlib
from collections import Counter
from typing import List, Dict

import httpx
import jieba

from core.config import get_settings
from core.logging import log
from core.exceptions import LLMError
from core.tracing import span

settings = get_settings()


class EmbeddingService:
    """Embedding service: dense via API, sparse via local jieba hashing."""

    def __init__(self):
        self.vocab_size = 250000
        self.dense_api_key = settings.siliconflow_embedding_api_key or settings.siliconflow_api_key
        self.dense_base_url = settings.siliconflow_embedding_base_url or settings.siliconflow_base_url
        self.dense_model = settings.siliconflow_embedding_model

    async def embed_dense(self, texts: List[str]) -> List[List[float]]:
        """Embed multiple texts into dense vectors via SiliconFlow API."""
        if not texts:
            return []

        async with span("embedding.dense", {"model": self.dense_model, "count": len(texts)}):
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{self.dense_base_url}/embeddings",
                        headers={"Authorization": f"Bearer {self.dense_api_key}"},
                        json={
                            "model": self.dense_model,
                            "input": texts,
                            "encoding_format": "float",
                        },
                        timeout=60.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()["data"]
                    # Preserve order returned by API (OpenAI spec guarantees same order)
                    return [item["embedding"] for item in data]
            except httpx.HTTPError as e:
                log.error(f"Dense embedding HTTP error: {e}")
                raise LLMError(f"Failed to embed dense vectors via API: {str(e)}")
            except Exception as e:
                log.error(f"Dense embedding error: {e}")
                raise LLMError(f"Failed to embed dense vectors: {str(e)}")

    async def embed_sparse(self, texts: List[str]) -> List[Dict[int, float]]:
        """Embed multiple texts into sparse lexical vectors via jieba + feature hashing."""
        if not texts:
            return []

        async with span("embedding.sparse", {"count": len(texts)}):
            try:
                loop = asyncio.get_event_loop()
                return await loop.run_in_executor(None, self._sparse_sync, texts)
            except Exception as e:
                log.error(f"Sparse embedding error: {e}")
                raise LLMError(f"Failed to embed sparse vectors: {str(e)}")

    def _sparse_sync(self, texts: List[str]) -> List[Dict[int, float]]:
        results = []
        for text in texts:
            words = list(jieba.cut(text))
            # Filter single-char noise (punctuation, particles, etc.)
            words = [w.strip() for w in words if len(w.strip()) > 1]
            word_counts = Counter(words)

            sparse = {}
            for word, count in word_counts.items():
                token_id = int(hashlib.md5(word.encode("utf-8")).hexdigest(), 16) % self.vocab_size
                # Sub-linear TF: first occurrence = 1.0, subsequent +0.3
                weight = 1.0 + (count - 1) * 0.3
                # Resolve collisions by taking the max weight
                sparse[token_id] = max(sparse.get(token_id, 0.0), weight)

            results.append(sparse)
        return results

    async def embed_sparse_dense(self, texts: List[str]) -> List[dict]:
        """bge-m3 hybrid: one call returns both dense and sparse vectors.

        Returns:
            [{"dense": [1024 floats], "sparse": {token_id: weight, ...}}, ...]
        """
        if not texts:
            return []

        async with span("embedding.hybrid", {"model": self.dense_model, "count": len(texts)}):
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{self.dense_base_url}/embeddings",
                        headers={"Authorization": f"Bearer {self.dense_api_key}"},
                        json={
                            "model": self.dense_model,
                            "input": texts,
                            "encoding_format": "float",
                        },
                        timeout=60.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()["data"]
                    results = []
                    for item in data:
                        dense = item["embedding"]
                        sparse_raw = item.get("sparse_embedding", {})
                        sparse = {}
                        if sparse_raw:
                            token_ids = sparse_raw.get("token_ids", [])
                            weights = sparse_raw.get("weights", [])
                            sparse = dict(zip(token_ids, weights))
                        results.append({"dense": dense, "sparse": sparse})
                    return results
            except httpx.HTTPError as e:
                log.error(f"Hybrid embedding HTTP error: {e}")
                raise LLMError(f"Failed to embed via API: {str(e)}")
            except Exception as e:
                log.error(f"Hybrid embedding error: {e}")
                raise LLMError(f"Failed to embed: {str(e)}")

    async def embed_text(self, text: str) -> List[float]:
        """Embed single text into dense vector (backward compatible)."""
        return (await self.embed_dense([text]))[0]

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Embed multiple texts into dense vectors (backward compatible)."""
        return await self.embed_dense(texts)

    def tokenize_for_tsvector(self, text: str) -> str:
        """Tokenize text with jieba, return space-joined tokens for to_tsvector('simple', ...)."""
        words = list(jieba.cut(text))
        words = [w.strip() for w in words if len(w.strip()) > 1]
        return " ".join(words)
