"""
Knowledge base tests.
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
            "username": "kbtest",
            "email": "kbtest@example.com",
            "password": "testpassword123",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "kbtest",
            "password": "testpassword123",
        },
    )
    return response.json()["access_token"]


def test_create_knowledge_base():
    """Test creating knowledge base."""
    token = get_auth_token()

    response = client.post(
        "/api/v1/knowledge-bases",
        json={
            "name": "Test KB",
            "description": "Test description",
            "is_public": False,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test KB"
    assert data["description"] == "Test description"


def test_list_knowledge_bases():
    """Test listing knowledge bases."""
    token = get_auth_token()

    response = client.get(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_get_knowledge_base():
    """Test getting knowledge base by ID."""
    token = get_auth_token()

    # Create first
    create_response = client.post(
        "/api/v1/knowledge-bases",
        json={
            "name": "Test KB 2",
            "description": "Test description",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    kb_id = create_response.json()["id"]

    # Get
    response = client.get(
        f"/api/v1/knowledge-bases/{kb_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == kb_id
