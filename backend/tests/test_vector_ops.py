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
        # jieba splits "机器学习" into "机器" + "学习"; verify meaningful tokens exist
        assert "机器" in result
        assert "学习" in result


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
