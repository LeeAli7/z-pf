import pytest
from httpx import AsyncClient, ASGITransport
from miniapp_api.main import app


@pytest.fixture
def client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_health_endpoint(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_auth_requires_telegram_data(client):
    resp = await client.post("/auth/telegram", json={"init_data": "", "user": {}})
    assert resp.status_code in (400, 422)


@pytest.mark.asyncio
async def test_api_providers_requires_auth(client):
    resp = await client.get("/api/providers")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_api_chat_requires_auth(client):
    resp = await client.post("/api/chat", json={"message": "hello"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_api_groups_list_requires_auth(client):
    resp = await client.get("/api/groups/list")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_api_vibe_projects_requires_auth(client):
    resp = await client.get("/api/vibe/projects")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_api_vibe_workspace_requires_auth(client):
    resp = await client.get("/api/vibe/workspace")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_api_multimodal_requires_auth(client):
    resp = await client.post("/api/multimodal", data={"mode": "vision"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_cors_headers(client):
    resp = await client.options("/health", headers={
        "Origin": "https://telegram.org",
        "Access-Control-Request-Method": "GET",
    })
    assert resp.status_code == 200
    assert "access-control-allow-origin" in resp.headers


@pytest.mark.asyncio
async def test_static_files_served(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
