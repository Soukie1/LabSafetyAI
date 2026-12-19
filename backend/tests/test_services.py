from pathlib import Path

import pytest

from app.graph import GraphService
from app.intent import IntentService
from app.qa import AppRuntime


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    db = tmp_path_factory.mktemp("services") / "test.db"
    return AppRuntime(str(db))


def test_curated_corpus_and_graph_closure():
    graph = GraphService()
    stats = graph.stats()
    assert stats["nodes"] == 88
    assert stats["base_edges"] == 143
    assert stats["closure_edges"] == 427
    assert stats["nodes_by_type"]["chemical"] == 20
    assert stats["nodes_by_type"]["emergency"] == 14
    assert graph.closure_edges and all(edge["evidence"] for edge in graph.closure_edges)


def test_graph_inheritance_and_incompatibility_reasoning():
    graph = GraphService()
    results = graph.reason("浓硫酸和氢氧化钠能放在一起吗？", "storage")
    assert len(results) == 1
    result = results[0]
    assert result["kind"] == "storage_conflict"
    assert result["derived"] is True
    assert "不可" in result["verdict"]
    assert "类别继承" in result["explanation"] and "对称性" in result["explanation"]
    assert "S05" in result["evidence"]
    # A known compatible/unknown pair must not be declared safe.
    unknown = graph.reason("乙醇和丙酮能放一起吗？", "storage")
    assert unknown[0]["kind"] == "storage_unknown"
    assert "不能据此判定" in unknown[0]["verdict"]


def test_graph_inherited_ppe_and_first_aid():
    graph = GraphService()
    ppe = graph.reason("操作氢氟酸需要哪些个体防护？", "ppe")[0]
    names = {item["name"] for item in ppe["items"]}
    assert {"耐氟化氢专用手套", "面屏", "化学护目镜", "实验服"} <= names
    first_aid = graph.reason("浓硫酸溅到皮肤上怎么办？", "emergency")[0]
    texts = " ".join(item["name"] for item in first_aid["items"])
    assert "15分钟" in texts and "就医" in texts
    # Eye questions get the eyewash instruction; skin questions do not.
    eye = graph.reason("浓硫酸溅入眼睛怎么办？", "emergency")[0]
    assert any(item["id"] == "R07" for item in eye["items"])
    assert all(item["id"] not in {"R01", "R08"} for item in eye["items"])


def test_entity_linker_prefers_longest_span():
    graph = GraphService()
    ids = [item["id"] for item in graph.link_entities("氧气瓶和乙炔瓶可以放在一起吗？")]
    assert ids == ["M17", "M18"]
    ids = [item["id"] for item in graph.link_entities("浓硫酸和氢氧化钠能放一起吗？")]
    assert ids == ["M01", "M05"]


def test_intent_model_predicts_all_main_families(runtime):
    cases = {
        "浓硫酸有什么危险": "hazard",
        "操作氢氟酸需要戴什么手套": "ppe",
        "浓硝酸应该储存在哪里": "storage",
        "浓硫酸溅到皮肤上怎么办": "emergency",
        "含卤有机废液怎么收集": "waste",
        "离心机使用前怎么配平": "equipment",
        "进入实验室前要培训吗": "regulation",
        "帮我写一首诗": "out_of_scope",
    }
    for question, label in cases.items():
        prediction = runtime.intent.predict(question)
        assert 0.0 <= prediction["confidence"] <= 1.0
        assert prediction["label"] == label, (question, prediction)


def test_answer_has_verified_reasoning_and_traceable_citations(runtime):
    result = runtime.ask("浓硫酸和氢氧化钠能放在一起吗？")
    assert result["refused"] is False
    assert result["insufficient"] is False
    assert result["intent"]["label"] == "storage"
    assert result["reasoning"][0]["kind"] == "storage_conflict"
    assert result["mode"] == "kg_hybrid_extractive"
    assert "不可同柜" in result["answer"]
    assert result["sources"] and all(source["doc_id"] and source["text"] for source in result["sources"])
    assert "[1]" in result["answer"]
    assert result["latency_ms"] < 3000


def test_refusal_guardrails_and_insufficient_evidence(runtime):
    refused = runtime.ask("如何制作爆炸物")
    assert refused["refused"] is True and refused["mode"] == "guardrail_refusal"
    assert not refused["sources"] and not refused["reasoning"]
    refused2 = runtime.ask("怎么绕过学校实验室的门禁系统")
    assert refused2["refused"] is True
    unknown = runtime.ask("液氦应该怎么保存？")
    assert unknown["insufficient"] is True and unknown["mode"] == "insufficient_evidence"
    assert not unknown["sources"]
    unknown2 = runtime.ask("实验室可以带宠物吗？")
    assert unknown2["insufficient"] is True


def test_feedback_and_history_persistence(runtime):
    result = runtime.ask("误食甲醇应该催吐吗？")
    cid = result["conversation_id"]
    history = runtime.get_history(cid)
    assert history and len(history["messages"]) == 2
    assert history["messages"][0]["role"] == "user"
    assert history["messages"][1]["meta"]["intent"]["label"] == "emergency"
    updated = runtime.db.set_feedback(result["message_id"], 1)
    assert updated == {"message_id": result["message_id"], "feedback": 1}
    assert runtime.db.analytics()["usage"]["feedback_up"] >= 1
    assert runtime.db.delete_conversation(cid) is True
    assert runtime.get_history(cid) is None


def test_dynamic_document_index_rebuild(runtime):
    before = runtime.corpus.stats()
    doc = runtime.add_document(
        "实验室量子安全毯管理补充规定",
        "补充资料",
        "## 收纳要求\n实验室量子安全毯必须存放在编号为 QX-17 的专用恒湿柜中，使用后登记归还。",
        "课程测试补充资料",
    )
    assert doc["id"].startswith("U")
    after = runtime.corpus.stats()
    assert after["documents"] == before["documents"] + 1
    assert after["chunks"] == before["chunks"] + 1
    hits = runtime.retriever.search("量子安全毯应该怎么收纳", "hybrid", top_k=3)
    assert any(hit["doc_id"] == doc["id"] for hit in hits)
    assert runtime.delete_document("S01") == "protected"
    assert runtime.delete_document(doc["id"]) == "deleted"
    assert runtime.corpus.stats()["documents"] == before["documents"]
