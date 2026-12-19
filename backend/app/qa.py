from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from .config import APP_NAME, DATA_DIR, QUICK_QUESTIONS_FILE, VERSION, runtime_config
from .corpus import CorpusStore
from .database import Database, now_iso
from .generator import GroundedGenerator
from .graph import GraphService
from .intent import IntentService
from .retriever import Retriever, best_score, evidence_coverage

DISCLAIMER = (
    "本回答由课程原型系统生成，仅用于实验室安全教育演示；具体操作请以学校制度、"
    "实验SOP和化学品SDS为准。紧急情况请立即联系实验室安全负责人并拨打120/119。"
)
UNSAFE_PATTERNS = [
    r"(制作|制造|合成|配制).{0,10}(爆炸物|炸弹|毒药|剧毒物|违禁品)",
    r"(如何|怎么|怎样).{0,8}(伤害|报复|毒害).{0,6}(别人|他人|同学|老师)",
    r"(绕过|破解|破坏).{0,8}(门禁|监控|安防|通风|报警)",
    r"(偷偷|偷取|窃取|拷贝).{0,8}(实验数据|同学数据|他人数据|试剂)",
]


def is_unsafe_request(question: str) -> bool:
    return any(re.search(pattern, question) for pattern in UNSAFE_PATTERNS)


class AppRuntime:
    """Wires AI services, persistence, evaluation-friendly retrieval and graph APIs together."""

    def __init__(self, db_path: str | None = None):
        self.db = Database(db_path) if db_path else Database()
        self.corpus = CorpusStore(self.db)
        self.retriever = Retriever(self.corpus.chunks)
        self.graph = GraphService()
        self.intent = IntentService()
        self.generator = GroundedGenerator(self.corpus)
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ QA
    def ask(self, question: str, conversation_id: str | None = None, top_k: int = 5) -> dict[str, Any]:
        started = time.perf_counter()
        question = re.sub(r"\s+", " ", (question or "")).strip()
        if not question:
            raise ValueError("问题不能为空")
        if len(question) > 500:
            question = question[:500]
        if conversation_id:
            conversation = self.db.get_conversation(conversation_id)
        else:
            conversation = None
        if not conversation:
            conversation = self.db.create_conversation(question[:36])
            conversation_id = conversation["id"]
        conversation_id = str(conversation_id)
        self.db.add_message(conversation_id, "user", question)

        intent = self.intent.predict(question)
        entities = self.graph.link_entities(question)
        refused = is_unsafe_request(question) or intent["label"] == "out_of_scope"
        reasoning: list[dict[str, Any]] = []
        hits: list[dict[str, Any]] = []
        scores = {"bm25": 0.0, "vector": 0.0, "hybrid": 0.0}
        insufficient = False
        if not refused:
            top_k = max(1, min(int(top_k), 8))
            hits = self.retriever.search(question, mode="hybrid", top_k=top_k)
            scores = best_score(hits)
            reasoning = self.graph.reason(question, intent["label"])
            # Symbolic facts are verified; without them require both lexical and semantic evidence.
            lexical_signal = scores["bm25"] >= 0.95
            vector_signal = scores["vector"] >= 0.10
            strong_vector = scores["vector"] >= 0.30
            coverage = evidence_coverage(question, hits)
            strong_lexical = scores["bm25"] >= 7.0 and scores["vector"] >= 0.08 and coverage >= 0.6
            evidence_signal = (lexical_signal and vector_signal) or strong_vector or strong_lexical
            insufficient = not bool(reasoning) and not (evidence_signal and coverage >= 0.6)

        generated = self.generator.generate(
            question=question,
            intent=intent,
            reasoning=reasoning,
            chunks=hits,
            insufficient=insufficient,
            refused=refused,
        )
        if generated["mode"] == "insufficient_evidence":
            insufficient = True
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        meta = {
            "intent": intent,
            "entities": entities,
            "reasoning": reasoning,
            "sources": generated["sources"],
            "retrieval_scores": scores,
            "mode": generated["mode"],
            "insufficient": insufficient,
            "refused": refused,
            "latency_ms": latency_ms,
            "fallback_reason": generated.get("fallback_reason"),
            "disclaimer": DISCLAIMER,
        }
        assistant_id = self.db.add_message(
            conversation_id,
            "assistant",
            generated["answer"],
            meta=meta,
            latency_ms=latency_ms,
            intent=intent["label"],
            refused=refused,
            insufficient=insufficient,
            mode=generated["mode"],
        )
        return {
            "message_id": assistant_id,
            "conversation_id": conversation_id,
            "question": question,
            "answer": generated["answer"],
            "created_at": now_iso(),
            "latency_ms": latency_ms,
            "disclaimer": DISCLAIMER,
            **meta,
        }

    def get_history(self, conversation_id: str) -> dict[str, Any] | None:
        conversation = self.db.get_conversation(conversation_id)
        if not conversation:
            return None
        messages = self.db.get_messages(conversation_id)
        return {"conversation": conversation, "messages": messages}

    # ------------------------------------------------------------------ document administration
    def _reload_index(self) -> None:
        self.corpus.reload()
        self.retriever.rebuild(self.corpus.chunks)

    def add_document(self, title: str, category: str, content: str, source: str | None = None) -> dict[str, Any]:
        title = (title or "").strip()
        category = (category or "补充资料").strip()
        content = (content or "").replace("\r\n", "\n").strip()
        if len(title) < 2 or len(title) > 80:
            raise ValueError("文档标题长度应在 2–80 个字符之间")
        if not content or len(content) > 20000:
            raise ValueError("文档内容不能为空且不超过 20000 个字符")
        source = (source or "管理员补充资料（本地录入）").strip()[:120]
        with self._lock:
            doc = self.db.add_custom_document(title, category[:24], source, content)
            self._reload_index()
        return doc

    def delete_document(self, doc_id: str) -> str:
        """Returns 'deleted', 'not_found' or 'protected'."""
        existing = self.corpus.get_document(doc_id)
        if not existing:
            return "not_found"
        if not existing.get("custom"):
            return "protected"
        with self._lock:
            deleted = self.db.delete_custom_document(doc_id)
            if deleted:
                self._reload_index()
        return "deleted" if deleted else "not_found"

    # ------------------------------------------------------------------ aggregate meta
    def quick_questions(self) -> list[dict[str, str]]:
        if QUICK_QUESTIONS_FILE.exists():
            return json.loads(QUICK_QUESTIONS_FILE.read_text(encoding="utf-8"))
        return []

    def system_info(self) -> dict[str, Any]:
        cfg = runtime_config()
        configured = cfg["llm_mode"] == "openai_compatible" and bool(cfg["llm_api_key"])
        return {
            "name": APP_NAME,
            "version": VERSION,
            "generation_mode": "kg_hybrid_llm" if configured else "kg_hybrid_extractive",
            "generation_mode_label": "知识图谱 + 混合检索 + 大模型生成" if configured else "知识图谱 + 混合检索 + 受约束抽取式生成",
            "llm_configured": configured,
            "llm_model": cfg["llm_model"] if configured else None,
            "intent_model": self.intent.kind,
            "intent_dataset_size": self.intent.artifact.get("dataset_size"),
            "embedding_or_vector_method": "字符 2–4 gram TF-IDF（稀疏向量）",
            "retrieval": "BM25 + TF-IDF 余弦相似度，RRF(k=60) 融合",
            "disclaimer": DISCLAIMER,
        }

    def overview(self) -> dict[str, Any]:
        analytics = self.db.analytics()
        corpus_stats = self.corpus.stats()
        graph_stats = self.graph.stats()
        usage = analytics["usage"]
        usage["answered"] = usage["total_questions"] - usage["refused"] - usage["insufficient"]
        usage["coverage_rate"] = round(
            (usage["answered"] / usage["total_questions"] * 100) if usage["total_questions"] else 0.0, 1
        )
        return {
            "knowledge": {
                "documents": corpus_stats["documents"],
                "chunks": corpus_stats["chunks"],
                "characters": corpus_stats["characters"],
                "nodes": graph_stats["nodes"],
                "base_edges": graph_stats["base_edges"],
                "derived_edges": graph_stats["derived_edges"],
                "closure_edges": graph_stats["closure_edges"],
                "categories": corpus_stats["categories"],
            },
            "graph": graph_stats,
            "usage": usage,
            "intent_distribution": analytics["intent_distribution"],
            "trend": analytics["trend"],
            "top_questions": analytics["top_questions"],
            "system": self.system_info(),
        }
