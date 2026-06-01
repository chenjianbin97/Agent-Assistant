"""
RAG tests.
"""
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def get_auth_token():
    """Get authentication token."""
    # Register and login
    client.post(
        "/api/v1/auth/register",
        json={
            "username": "ragtest",
            "email": "ragtest@example.com",
            "password": "testpassword123",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "ragtest",
            "password": "testpassword123",
        },
    )
    return response.json()["access_token"]


def test_rewrite_question():
    """Test question rewriting."""
    token = get_auth_token()

    response = client.post(
        "/api/v1/rag/rewrite",
        json={
            "question": "What is AI?",
            "context": None,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "original_question" in data
    assert "rewritten_question" in data
    assert "rewrite_type" in data


def test_identify_intent():
    """Test intent identification."""
    token = get_auth_token()

    response = client.post(
        "/api/v1/rag/intent",
        json={
            "question": "What is the weather today?",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "question" in data
    assert "intent" in data
    assert "confidence" in data
    assert "entities" in data
