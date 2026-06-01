"""
Rerank service using Cross-Encoder models via SiliconFlow API.
"""
from typing import List, Dict, Any
import httpx
from core.config import get_settings
from core.logging import log
from core.tracing import span

settings = get_settings()


class RerankService:
    """Rerank service using BGE-reranker-v2-m3."""

    def __init__(self):
        api_key = settings.siliconflow_rerank_api_key or settings.siliconflow_api_key
        self.base_url = settings.siliconflow_rerank_base_url
        self.model = settings.siliconflow_rerank_model
        self.api_key = api_key

    async def rerank(
        self,
        query: str,
        documents: List[str],
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """对文档列表进行重排序，返回相关性分数和索引。"""
        if not documents:
            return []

        async with span("rerank", {"model": self.model, "doc_count": len(documents), "top_k": top_k}):
            try:
                async with httpx.AsyncClient(base_url=self.base_url, timeout=60.0) as client:
                    response = await client.post(
                        "/rerank",
                        json={
                            "model": self.model,
                            "query": query,
                            "documents": documents,
                            "top_k": min(top_k, len(documents)),
                        },
                        headers={"Authorization": f"Bearer {self.api_key}"},
                    )
                    response.raise_for_status()
                    result = response.json()
                    log.info(f"[rerank] returned {len(result.get('results', []))} results")
                    return [
                        {
                            "index": r["index"],
                            "relevance_score": r["relevance_score"],
                        }
                        for r in result.get("results", [])
                    ]
            except Exception as e:
                log.error(f"Rerank error: {e}")
                return []
