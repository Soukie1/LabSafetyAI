from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from .config import runtime_config
from .corpus import CorpusStore
from .retriever import expand_query, tokenize

REFUSAL_TEXT = (
    "该问题超出实验室安全知识问答范围，或涉及危险、违规操作，我不能提供相关指导。"
    "如果你有实验室安全方面的合规问题，欢迎继续提问，例如化学品的危害、防护、储存、应急处置或废物处置。"
)
INSUFFICIENT_TEXT = (
    "知识库中暂未找到足够可靠的依据来回答这个问题。为避免误导，我不会进行猜测。"
    "请补充化学品名称、操作场景或浓度等信息，并查阅相应化学品的安全技术说明书和学校实验室制度；"
    "紧急情况请立即联系实验室安全负责人。"
)


class SourceRegistry:
    """Deduplicated source list with stable numeric citation labels."""

    def __init__(self, corpus: CorpusStore, question: str):
        self.corpus = corpus
        self.question = question
        self.entries: list[dict[str, Any]] = []
        self.by_doc: dict[str, int] = {}
        self.by_chunk: dict[str, int] = {}
        self.q_tokens = set(tokenize(expand_query(question)))

    def add_chunk(self, chunk: Any) -> int:
        if not isinstance(chunk, dict):
            chunk = chunk.to_dict()
        doc_id = chunk["doc_id"]
        chunk_id = chunk["chunk_id"]
        if chunk_id in self.by_chunk:
            return self.by_chunk[chunk_id]
        index = len(self.entries) + 1
        self.entries.append(
            {
                "index": index,
                "chunk_id": chunk["chunk_id"],
                "doc_id": doc_id,
                "title": chunk["title"],
                "category": chunk.get("category", ""),
                "heading": chunk["heading"],
                "text": chunk["text"],
                "source": chunk.get("source", ""),
                "scores": chunk.get("scores", {}),
            }
        )
        self.by_chunk[chunk_id] = index
        self.by_doc.setdefault(doc_id, index)
        return index

    def ensure_doc(self, doc_id: str) -> int | None:
        if not doc_id:
            return None
        if doc_id in self.by_doc:
            return self.by_doc[doc_id]
        candidates = [chunk for chunk in self.corpus.chunks if chunk.doc_id == doc_id]
        if not candidates:
            return None
        candidates.sort(
            key=lambda c: len(self.q_tokens & set(tokenize(f"{c.heading} {c.text}"))),
            reverse=True,
        )
        return self.add_chunk(candidates[0])

    def cite(self, docs: list[str] | tuple[str, ...] | set[str]) -> str:
        indexes: list[int] = []
        for doc_id in docs:
            index = self.ensure_doc(doc_id)
            if index is not None and index not in indexes:
                indexes.append(index)
        return "".join(f"[{i}]" for i in sorted(indexes))

    def sources(self) -> list[dict[str, Any]]:
        return sorted(self.entries, key=lambda item: item["index"])

    def used(self, answer: str) -> list[dict[str, Any]]:
        cited = {int(number) for number in re.findall(r"\[(\d+)\]", answer)}
        return [entry for entry in self.sources() if entry["index"] in cited]

    def compress(self, answer: str) -> tuple[str, list[dict[str, Any]]]:
        """Remove uncited candidates and renumber surviving citations contiguously."""
        used_entries = self.used(answer)
        mapping = {entry["index"]: new_index for new_index, entry in enumerate(used_entries, start=1)}
        compressed_answer = re.sub(
            r"\[(\d+)\]",
            lambda match: f"[{mapping[int(match.group(1))]}]" if int(match.group(1)) in mapping else match.group(0),
            answer,
        )
        compressed_entries = [{**entry, "index": mapping[entry["index"]]} for entry in used_entries]
        return compressed_answer, sorted(compressed_entries, key=lambda entry: entry["index"])


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？；])", text.replace("\n", ""))
    return [part.strip() for part in parts if len(part.strip()) >= 8]


def _sentence_score(sentence: str, question: str) -> float:
    q_tokens = set(tokenize(question))
    s_tokens = set(tokenize(sentence))
    if not q_tokens:
        return 0.0
    overlap = len(q_tokens & s_tokens)
    bigrams_q = {question[i:i + 2] for i in range(len(question) - 1) if re.match(r"[\u4e00-\u9fff]{2}", question[i:i + 2])}
    bigrams_s = {sentence[i:i + 2] for i in range(len(sentence) - 1)}
    return overlap * 1.2 + len(bigrams_q & bigrams_s) * 0.25


def best_sentences(text: str, question: str, count: int = 2) -> list[str]:
    sentences = _split_sentences(text)
    if not sentences:
        return [text]
    indexed = list(enumerate(sentences))
    indexed.sort(key=lambda item: (-_sentence_score(item[1], question), item[0]))
    selected = sorted(indexed[:count], key=lambda item: item[0])
    return [sentence for _, sentence in selected]


INTENT_HINTS: dict[str, list[str]] = {
    "hazard": ["危险", "危害", "腐蚀", "有毒", "毒性", "易燃", "刺激性", "挥发", "氧化", "爆炸", "窒息", "放热"],
    "ppe": ["佩戴", "手套", "护目镜", "面屏", "实验服", "围裙", "防护", "洗手", "衣着", "鞋"],
    "first_aid": ["冲洗", "就医", "接触", "脱去", "污染", "急救", "停止", "切断电源", "转移", "误食", "催吐", "冻伤", "复温", "心肺复苏"],
    "spill_action": ["泄漏", "吸附", "疏散", "警戒", "通风", "撤离", "收集", "覆盖", "隔离"],
    "fire_action": ["着火", "火灾", "灭火", "119", "疏散", "撤离", "灭火器", "燃烧"],
    "storage_conflict": ["分开", "分柜", "分托盘", "二次容器", "混存", "混放", "禁混存", "隔离", "同柜", "同托盘", "一起存放"],
    "storage_rule": ["储存", "存放", "分开", "隔离", "阴凉", "通风", "避光", "标签", "容器", "冰箱", "防爆"],
    "waste": ["废液", "废物", "分类", "收集", "标签", "专用", "废液桶", "混合", "回收", "移交", "下水道"],
    "equipment": ["使用前", "检查", "操作", "视窗", "防护", "不得", "严禁", "禁止", "配平", "盖紧", "运行", "容器", "存放"],
    "guideline": ["不得", "严禁", "禁止", "必须", "缓慢", "分开", "冲洗", "检测"],
    "emergency": ["立即", "停止", "切断电源", "冲洗", "就医", "灭火", "泄漏", "疏散", "撤离", "报告", "维修", "不要", "不得", "禁止"],
    "regulation": ["禁止", "不得", "必须", "培训", "考核", "审批", "报告", "演练", "自查", "值守", "饮食", "佩戴", "记录", "隐患"],
}


def _support_hints(reasoning: list[dict[str, Any]]) -> list[str]:
    hints: list[str] = []
    for result in reasoning:
        kind = result["kind"]
        relation = result["relation"]
        keys = []
        if kind == "storage_conflict":
            keys.append("storage_conflict")
        if relation in ("first_aid", "spill_action", "fire_action", "first_aid"):
            keys.append(relation)
        if kind == "guideline":
            keys.append("guideline")
        elif kind == "storage_rule":
            keys.append("storage_rule")
        elif kind in INTENT_HINTS:
            keys.append(kind)
        for key in keys:
            for hint in INTENT_HINTS.get(key, []):
                if hint not in hints:
                    hints.append(hint)
    return hints


def select_support_sentences(
    question: str,
    chunks: list[dict[str, Any]],
    reasoning: list[dict[str, Any]],
    intent_label: str = "",
    count: int = 1,
) -> list[tuple[str, dict[str, Any]]]:
    hints = _support_hints(reasoning)
    for key in ([intent_label] if intent_label and not reasoning else []):
        for hint in INTENT_HINTS.get(key, []):
            if hint not in hints:
                hints.append(hint)
    evidence_docs = {doc for result in reasoning for doc in result.get("evidence", [])}
    matching_question = expand_query(question)
    candidates: list[tuple[float, int, int, str, dict[str, Any]]] = []
    candidate_chunks = chunks[:5] if reasoning else chunks[:2]
    hint_weight = 0.4 if reasoning else 0.15
    for chunk_rank, chunk in enumerate(candidate_chunks):
        for sentence_rank, sentence in enumerate(_split_sentences(chunk["text"])):
            score = _sentence_score(sentence, matching_question)
            hint_hits = sum(1 for hint in hints if hint in sentence)
            # With symbolic facts available, prefer sentences that match the intended relation
            # (e.g. first-aid hints) to avoid pulling an unrelated "leak" sentence. Without
            # symbolic facts, hints only boost ranking because the answer may be phrased plainly.
            if reasoning and hints and not hint_hits:
                continue
            score += hint_weight * hint_hits
            if chunk["doc_id"] in evidence_docs:
                score += 0.35
            if "泄漏" in sentence and "泄漏" not in question and any(r["relation"] == "first_aid" for r in reasoning):
                score -= 1.6
            candidates.append((score, -chunk_rank, -sentence_rank, sentence, chunk))
    if not candidates:
        # No candidate contained a hint: fall back to pure lexical overlap.
        for chunk_rank, chunk in enumerate(chunks[:3]):
            for sentence_rank, sentence in enumerate(_split_sentences(chunk["text"])):
                candidates.append((_sentence_score(sentence, matching_question), -chunk_rank, -sentence_rank, sentence, chunk))
    candidates.sort(key=lambda item: item[:3], reverse=True)
    selected: list[tuple[str, dict[str, Any]]] = []
    top_score = candidates[0][0] if candidates else 0.0
    for score, _, _, sentence, chunk in candidates:
        if selected and score < top_score * 0.62:
            continue
        if sentence not in [item[0] for item in selected]:
            selected.append((sentence, chunk))
        if len(selected) >= count:
            break
    return selected


class GroundedGenerator:
    """KG-conditioned answer composer with an offline extractive mode and an optional LLM adapter."""

    def __init__(self, corpus: CorpusStore):
        self.corpus = corpus

    def generate(
        self,
        *,
        question: str,
        intent: dict[str, Any],
        reasoning: list[dict[str, Any]],
        chunks: list[dict[str, Any]],
        insufficient: bool = False,
        refused: bool = False,
    ) -> dict[str, Any]:
        registry = SourceRegistry(self.corpus, question)
        for result in reasoning:
            for doc_id in result.get("evidence", []):
                registry.ensure_doc(doc_id)
        for chunk in chunks:
            registry.add_chunk(chunk)

        if refused:
            return {
                "answer": REFUSAL_TEXT,
                "mode": "guardrail_refusal",
                "sources": [],
                "fallback_reason": None,
            }
        if insufficient and not reasoning:
            return {
                "answer": INSUFFICIENT_TEXT,
                "mode": "insufficient_evidence",
                "sources": [],
                "fallback_reason": None,
            }

        cfg = runtime_config()
        if cfg["llm_mode"] == "openai_compatible" and cfg["llm_api_key"]:
            try:
                answer = self._llm_answer(cfg, question, chunks, reasoning, registry)
                compressed, sources = registry.compress(answer)
                return {"answer": compressed, "mode": "kg_hybrid_llm", "sources": sources, "fallback_reason": None}
            except Exception as exc:  # online generation must never take the offline path down
                offline = self._offline_answer(question, intent, reasoning, chunks, registry)
                compressed, sources = registry.compress(offline)
                return {
                    "answer": compressed,
                    "mode": "kg_hybrid_extractive_fallback",
                    "sources": sources,
                    "fallback_reason": type(exc).__name__,
                }

        answer = self._offline_answer(question, intent, reasoning, chunks, registry)
        mode = "kg_hybrid_extractive" if reasoning else "hybrid_extractive"
        compressed, sources = registry.compress(answer)
        return {"answer": compressed, "mode": mode, "sources": sources, "fallback_reason": None}

    # ------------------------------------------------------------------ offline composer
    def _offline_answer(
        self,
        question: str,
        intent: dict[str, Any],
        reasoning: list[dict[str, Any]],
        chunks: list[dict[str, Any]],
        registry: SourceRegistry,
    ) -> str:
        paragraphs: list[str] = []
        covered_docs: set[str] = set()
        for result in reasoning:
            relation = result["relation"]
            kind = result["kind"]
            subject = result["subject"]["name"]
            items = result.get("items", [])
            names = [item["name"] for item in items]
            citation = registry.cite(result.get("evidence", []))
            covered_docs.update(result.get("evidence", []))
            if not items and kind != "storage_unknown":
                continue
            if kind == "hazard":
                paragraphs.append(f"根据知识图谱推理，{subject}具有以下危险特性：{'、'.join(names)}。{citation}")
            elif kind == "ppe":
                paragraphs.append(f"根据知识图谱推理，接触或操作{subject}时需要：{'、'.join(names)}。{citation}")
            elif kind == "storage_conflict":
                paragraphs.append(
                    f"结论：{result.get('verdict')}。{citation}\n{result.get('explanation', '')}"
                )
            elif kind == "storage_unknown":
                paragraphs.append(f"对于“{subject} + {result['title'].split(' × ')[-1].split(' 相容性')[0]}”：{result.get('verdict')}。{result.get('explanation', '')}")
            elif kind == "storage_rule":
                paragraphs.append(f"知识图谱给出的{subject}储存禁配包括：{'、'.join(names)}。{citation}")
            elif kind == "storage_equipment":
                # Keep the storage section focused; facilities are mentioned only for clarity.
                paragraphs.append(f"{subject}储存或使用时可涉及的设施包括：{'、'.join(names)}。{citation}")
            elif kind == "guideline":
                paragraphs.append(f"操作要点：{'；'.join(names)}。{citation}")
            elif relation == "first_aid":
                numbered = "；".join(f"{i}) {name}" for i, name in enumerate(names, 1))
                paragraphs.append(f"根据知识图谱推理，{subject}暴露后应：{numbered}。{citation}")
            elif relation == "spill_action":
                numbered = "；".join(f"{i}) {name}" for i, name in enumerate(names, 1))
                paragraphs.append(f"根据知识图谱推理，{subject}泄漏时应：{numbered}。{citation}")
            elif relation == "fire_action":
                numbered = "；".join(f"{i}) {name}" for i, name in enumerate(names, 1))
                paragraphs.append(f"根据知识图谱推理，{subject}火灾时应：{numbered}。{citation}")
            elif kind == "waste":
                paragraphs.append(f"根据知识图谱推理，{subject}产生的废物应归类为：{'、'.join(names)}。{citation}")
            elif kind == "equipment":
                paragraphs.append(f"根据知识图谱推理，{subject}涉及以下设备、设施或防护条件：{'、'.join(names)}。{citation}")

        # Add compact, extractive evidence sentences from the highest-ranked chunks.
        support_lines: list[str] = []
        if chunks:
            selected = select_support_sentences(
                question,
                chunks,
                reasoning,
                intent_label=intent.get("label", ""),
                count=1 if reasoning else 3,
            )
            for sentence, chunk in selected:
                source_index = registry.add_chunk(chunk)
                support_lines.append(f"“{sentence}” [{source_index}]")
        if support_lines:
            paragraphs.append("知识库检索依据：\n" + "\n".join(f"• {line}" for line in support_lines))
        if not paragraphs:
            return INSUFFICIENT_TEXT
        return "\n\n".join(paragraphs)

    # ------------------------------------------------------------------ optional LLM adapter
    def _llm_answer(
        self,
        cfg: dict[str, Any],
        question: str,
        chunks: list[dict[str, Any]],
        reasoning: list[dict[str, Any]],
        registry: SourceRegistry,
    ) -> str:
        context_lines = []
        for source in registry.sources():
            context_lines.append(
                f"[{source['index']}] 《{source['title']}》/{source['heading']}（{source['doc_id']}）：{source['text']}"
            )
        facts_lines = []
        for result in reasoning:
            names = "、".join(item["name"] for item in result.get("items", []))
            verdict = result.get("verdict") or ""
            explanation = result.get("explanation") or ""
            cite = registry.cite(result.get("evidence", []))
            facts_lines.append(
                f"{result['title']}：{names}。{verdict} {explanation} {cite}".strip()
            )
        system_prompt = (
            "你是高校实验室安全智能问答助手，面向课程教学演示。"
            "你只能陈述下面“已验证知识图谱事实”和“检索证据”中明确支持的内容，"
            "不得使用外部记忆补充具体数值、操作步骤或结论。每个关键结论后用[n]标注证据编号。"
            "若证据不足，请明确说明无法回答，不得猜测。涉及人身安全时优先建议停止操作、撤离、"
            "联系实验室安全负责人并拨打急救或火警电话。不得提供危险、违法或违规操作指导。"
            "回答使用简洁、严谨的中文，不使用 Markdown 标题。"
        )
        user_prompt = (
            f"用户问题：{question}\n\n已验证知识图谱事实：\n"
            + ("\n".join(facts_lines) if facts_lines else "无")
            + "\n\n检索证据（只能使用这些编号引用）：\n"
            + ("\n".join(context_lines) if context_lines else "无")
        )
        payload = {
            "model": cfg["llm_model"],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "stream": False,
        }
        request = urllib.request.Request(
            cfg["llm_base_url"] + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {cfg['llm_api_key']}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=cfg["llm_timeout"]) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        if not content:
            raise RuntimeError("empty LLM response")
        return content
