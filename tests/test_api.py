import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client():
    return TestClient(create_app(db_path=":memory:"))


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["knowledge_entries"] >= 60
    assert "supervisor" in body["agents"]


def test_index_serves_ui(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "跨境电商多智能体客服" in r.text


def test_chat_and_resume_flow(client):
    r = client.post("/chat", json={
        "message": "我要申请订单 ORD-1002 退款", "user_id": "user-1001",
        "thread_id": "api-1"})
    assert r.status_code == 200
    assert r.json()["status"] == "pending_approval"
    r2 = client.post("/chat/resume", json={"thread_id": "api-1", "approved": True})
    assert r2.status_code == 200
    assert r2.json()["status"] == "completed"
    tickets = client.get("/admin/tickets").json()["tickets"]
    assert len(tickets) == 1


def test_knowledge_search_endpoint(client):
    r = client.get("/knowledge/search", params={"q": "退款多久到账", "lang": "zh"})
    assert r.status_code == 200
    results = r.json()["results"]
    assert results and results[0]["slug"] == "refund-timeline"


def test_admin_sessions(client):
    client.post("/chat", json={"message": "查订单 ORD-1001", "thread_id": "api-2"})
    sessions = client.get("/admin/sessions").json()["sessions"]
    assert any(s["thread_id"] == "api-2" for s in sessions)
