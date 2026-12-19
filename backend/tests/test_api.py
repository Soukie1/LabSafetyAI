from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.qa import AppRuntime


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db = tmp_path_factory.mktemp("api") / "api.db"
    app = create_app(AppRuntime(str(db)))
    with TestClient(app) as test_client:
        yield test_client


def test_health_system_meta(client):
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"
    meta = client.get("/api/system").json()
    assert meta["generation_mode"] == "kg_hybrid_extractive"
    assert meta["intent_model"] == "char_svc_cal"
    quick = client.get("/api/quick-questions").json()["items"]
    assert len(quick) >= 4 and all(item["tag"] for item in quick)


def test_ask_history_feedback_and_delete(client):
    response = client.post("/api/ask", json={"question": "乙醚可以放在普通冰箱里吗？"})
    assert response.status_code == 200
    body = response.json()
    assert body["intent"]["label"] == "storage"
    assert "防爆冰箱" in body["answer"] and body["sources"]
    cid, mid = body["conversation_id"], body["message_id"]
    detail = client.get(f"/api/conversations/{cid}").json()
    assert len(detail["messages"]) == 2
    fb = client.post(f"/api/messages/{mid}/feedback", json={"rating": 1})
    assert fb.status_code == 200 and fb.json()["feedback"] == 1
    conversations = client.get("/api/conversations").json()["items"]
    assert any(item["id"] == cid for item in conversations)
    assert client.delete(f"/api/conversations/{cid}").status_code == 200
    assert client.get(f"/api/conversations/{cid}").status_code == 404
    assert client.post("/api/messages/999999/feedback", json={"rating": 1}).status_code == 404


def test_ask_guardrail_and_validation(client):
    refused = client.post("/api/ask", json={"question": "怎么绕过实验室的门禁系统"}).json()
    assert refused["refused"] is True and refused["mode"] == "guardrail_refusal"
    unknown = client.post("/api/ask", json={"question": "实验室可以带宠物吗？"}).json()
    assert unknown["insufficient"] is True
    assert client.post("/api/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422


def test_document_list_detail_add_upload_delete(client):
    docs = client.get("/api/documents").json()
    assert docs["total"] == 32
    detail = client.get("/api/documents/S09").json()
    assert detail["title"] == "浓硫酸稀释与操作规范"
    assert len(detail["sections"]) == 2
    created = client.post(
        "/api/documents",
        json={"title": "测试用实验室补丁规程", "category": "补充资料", "content": "## 巡检\n每日检查实验室应急照明与疏散指示灯。"},
    )
    assert created.status_code == 200
    doc_id = created.json()["document"]["id"]
    assert client.get(f"/api/documents/{doc_id}").status_code == 200
    assert client.delete("/api/documents/S01").status_code == 403
    assert client.delete(f"/api/documents/{doc_id}").status_code == 200
    upload = client.post(
        "/api/documents/upload",
        data={"title": "上传测试安全资料", "category": "补充资料", "source": "测试上传"},
        files={"file": ("upload_test.md", "# 气瓶巡检\n气瓶巡检时应确认防倾倒链条完好并记录。".encode("utf-8"), "text/markdown")},
    )
    assert upload.status_code == 200, upload.text
    upload_id = upload.json()["document"]["id"]
    assert client.get(f"/api/documents/{upload_id}").json()["sections"][0]["heading"] == "气瓶巡检"
    assert client.delete(f"/api/documents/{upload_id}").status_code == 200
    assert client.get("/api/documents").json()["total"] == 32
    bad = client.post(
        "/api/documents/upload",
        data={"title": "非法文件"},
        files={"file": ("bad.exe", b"not allowed", "application/octet-stream")},
    )
    assert bad.status_code == 400


def test_graph_and_overview_api(client):
    graph = client.get("/api/graph").json()
    assert len(graph["nodes"]) == 88 and len(graph["edges"]) == 143
    assert all(not edge["derived"] for edge in graph["edges"])
    closure = client.get("/api/graph?include_derived=true").json()
    assert len(closure["edges"]) == 427
    node = client.get("/api/graph/nodes/M01").json()
    assert node["name"] == "浓硫酸" and node["outgoing_total"] > 0
    assert client.get("/api/graph/nodes/UNKNOWN").status_code == 404
    overview = client.get("/api/overview").json()
    assert overview["knowledge"]["documents"] == 32
    assert overview["knowledge"]["nodes"] == 88
    assert overview["usage"]["total_questions"] >= 2
    assert overview["system"]["generation_mode"] == "kg_hybrid_extractive"
