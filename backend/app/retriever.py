from __future__ import annotations

import logging
import math
import re
import threading
from collections import Counter, defaultdict
from typing import Any, Iterable

import jieba
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from .corpus import Chunk

jieba.setLogLevel(logging.WARNING)

STOPWORDS = {
    "的", "了", "吗", "呢", "啊", "吧", "呀", "和", "与", "及", "或", "还是", "以及", "并", "并且",
    "在", "里", "中", "上", "下", "内", "外", "有", "是", "要", "会", "能", "可以", "可", "应该", "应当",
    "把", "被", "让", "给", "对", "对于", "关于", "时", "后", "前", "如果", "因为", "所以", "进行",
    "一个", "一种", "这种", "哪种", "哪些", "什么", "怎么", "怎样", "如何", "为什么", "怎么办", "多少",
    "多久", "是否", "能否", "能不能", "要不要", "需不需要", "请问", "一下", "告诉", "我", "你", "他", "她",
    "它", "我们", "你们", "他们", "这", "那", "这个", "那个", "需要", "注意", "问题", "该", "还", "也",
    "都", "就", "很", "较", "更", "最", "等", "等等", "时候", "情况", "方面", "东西", "可以吗", "好吗",
    "一般", "通常", "主要", "应该怎么", "有什么", "有哪些", "怎么样", "为什么",
}

DOMAIN_WORDS = [
    "浓硫酸", "浓盐酸", "浓硝酸", "氢氟酸", "氢氧化钠", "氢氧化钾", "高锰酸钾", "过氧化氢", "二氯甲烷", "三氯甲烷",
    "无水乙醚", "乙腈", "甲醇", "乙醇", "丙酮", "乙醚", "氢气", "氧气", "乙炔", "氮气", "液氮", "酸性腐蚀品",
    "腐蚀品", "易燃溶剂", "有机溶剂", "卤代溶剂", "氧化性物质", "氧化剂", "压缩气体", "低温液化气体", "洗眼器",
    "紧急喷淋", "通风橱", "防爆冰箱", "生物安全柜", "超净工作台", "离心机", "马弗炉", "鼓风烘箱", "高压灭菌锅",
    "灭火器", "灭火毯", "实验服", "护目镜", "面屏", "耐酸碱手套", "耐有机溶剂手套", "防低温手套", "二次容器",
    "防泄漏托盘", "气瓶架", "锐器盒", "废酸液", "废碱液", "含卤有机废液", "非卤代有机废液", "重金属废液",
    "应急处置", "急救", "泄漏", "着火", "火灾", "溅到", "溅入", "溅出", "混存", "混放", "混装", "禁配",
    "不相容", "酸入水", "过氧化物", "冻伤", "灼伤", "触电", "窒息", "刺激性", "挥发性", "腐蚀性", "氧化性",
    "易燃", "有毒", "毒性", "爆炸", "氧气瓶", "乙炔瓶", "氢气瓶", "氮气瓶", "普通冰箱", "防爆", "安全培训",
    "安全自查", "事故报告", "应急演练", "通风", "洗眼", "冲洗", "中和", "分类收集", "危险废物", "标签",
    "个人防护", "工程控制", "防护装备", "急救箱", "紧急喷淋装置", "洗眼器", "通风试剂柜", "避光试剂柜",
    "吃东西", "喝饮料", "吃喝", "进食", "带宠物", "宠物", "吸烟", "饮酒", "分开存放", "单独存放",
]

DOMAIN_SINGLE = set("酸碱水火毒气瓶柜锅泵阀灯源热冷")

_TOKEN_LOCK = threading.Lock()
_TOKENIZER_READY = False

# Lightweight query rewriting for colloquial expressions. It is deliberately rule-based and
# only used at query time, so the indexed corpus remains unchanged and fully reproducible.
QUERY_EXPANSIONS: list[tuple[str, list[str]]] = [
    ("吃东西", ["饮食", "食物"]),
    ("喝饮料", ["饮食", "饮料", "食物"]),
    ("进食", ["饮食", "食物"]),
    ("保存", ["储存", "存放"]),
    ("着火", ["火灾", "起火"]),
    ("起火", ["火灾", "着火"]),
    ("混放", ["混存", "单独存放"]),
    ("混存", ["混放", "禁混存"]),
    ("放一起", ["混存", "混放", "分开存放"]),
    ("放在一起", ["混存", "混放", "分开存放"]),
    ("洒出", ["泄漏", "洒落"]),
    ("洒了", ["泄漏", "洒落"]),
    ("洒在", ["泄漏", "洒落"]),
    ("戴什么", ["佩戴", "防护"]),
    ("戴哪种", ["佩戴", "防护"]),
    ("有毒吗", ["毒性", "有毒"]),
    ("有害吗", ["危害", "有害"]),
    ("可以倒", ["不得倒入", "收集", "处置"]),
]

GENERIC_QUERY_TERMS = {
    "实验", "实验室", "安全", "正确", "使用", "操作", "规范", "要求", "方法", "情况", "问题",
    "注意", "应该", "需要", "处理", "进行", "保存", "储存", "存放", "检查", "防止", "避免",
    "允许", "禁止", "主要", "常见", "通常", "一般", "基本", "有效", "相关", "具体", "一下",
    "是否", "能够", "能否", "可以", "要不要", "有没有", "怎样", "怎么", "如何", "为什么",
}

TOKEN_SYNONYMS: dict[str, list[str]] = {
    "吃东西": ["饮食", "食物"],
    "喝饮料": ["饮食", "饮料", "食物"],
    "进食": ["饮食", "食物"],
    "着火": ["火灾"],
    "起火": ["火灾", "着火"],
    "放一起": ["混存", "混放", "分开存放"],
    "放在一起": ["混存", "混放", "分开存放"],
    "有毒": ["毒性"],
    "饮料": ["饮食", "食物"],
    "戴": ["佩戴"],
}


def ensure_tokenizer() -> None:
    global _TOKENIZER_READY
    with _TOKEN_LOCK:
        if _TOKENIZER_READY:
            return
        for word in DOMAIN_WORDS:
            jieba.add_word(word, freq=200000)
        _TOKENIZER_READY = True


def tokenize(text: str) -> list[str]:
    """Chinese word-level tokenizer with domain terms; English/formulas kept in lowercase."""
    ensure_tokenizer()
    normalized = re.sub(r"\s+", " ", (text or "").lower()).strip()
    tokens: list[str] = []
    for token in jieba.lcut_for_search(normalized):
        token = token.strip()
        if not token or token in STOPWORDS:
            continue
        if re.fullmatch(r"[\u4e00-\u9fff]", token):
            if token not in DOMAIN_SINGLE:
                continue
        elif len(token) == 1 and not token.isalnum():
            continue
        elif len(token) == 1 and token.isascii() and not token.isdigit():
            continue
        elif len(token) == 1 and token.isdigit():
            continue
        tokens.append(token)
    return tokens


def expand_query(query: str) -> str:
    extras: list[str] = []
    for phrase, alternatives in QUERY_EXPANSIONS:
        if phrase in query:
            for alternative in alternatives:
                if alternative not in extras:
                    extras.append(alternative)
    return query + ((" " + " ".join(extras)) if extras else "")


def query_concepts(query: str) -> set[str]:
    """Specific query concepts used for evidence-coverage checks (generic verbs removed)."""
    concepts: set[str] = set()
    for token in tokenize(query):
        if token in GENERIC_QUERY_TERMS:
            continue
        concepts.add(token)
        for synonym in TOKEN_SYNONYMS.get(token, []):
            concepts.add(synonym)
    return concepts


def evidence_coverage(query: str, hits: list[dict[str, Any]]) -> float:
    concepts = query_concepts(query)
    if not concepts:
        return 0.0
    document_tokens: set[str] = set()
    for hit in hits[:3]:
        document_tokens.update(tokenize(f"{hit['title']} {hit['heading']} {hit['text']}"))
    covered = 0
    for concept in concepts:
        if concept in document_tokens or any(
            synonym in document_tokens for synonym in TOKEN_SYNONYMS.get(concept, [])
        ):
            covered += 1
    return covered / len(concepts)


class BM25Index:
    """Okapi BM25 implementation for transparent course experiments."""

    def __init__(self, texts: Iterable[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_tokens = [tokenize(t) for t in texts]
        self.n_docs = len(self.doc_tokens)
        self.doc_len = [len(t) for t in self.doc_tokens]
        self.avgdl = sum(self.doc_len) / self.n_docs if self.n_docs else 0.0
        self.tfs = [Counter(tokens) for tokens in self.doc_tokens]
        df: Counter[str] = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        self.idf = {
            term: math.log(1.0 + (self.n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query: str) -> np.ndarray:
        q_tokens = tokenize(query)
        result = np.zeros(self.n_docs, dtype=float)
        if not q_tokens:
            return result
        q_counts = Counter(q_tokens)
        for term, qtf in q_counts.items():
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, tf in enumerate(self.tfs):
                freq = tf.get(term, 0)
                if not freq:
                    continue
                denom = freq + self.k1 * (1.0 - self.b + self.b * self.doc_len[i] / (self.avgdl or 1.0))
                result[i] += idf * (freq * (self.k1 + 1.0) / denom) * (1.0 + 0.15 * (qtf - 1))
        return result


class Retriever:
    """Hybrid retriever combining BM25 and character n-gram TF-IDF via reciprocal rank fusion."""

    def __init__(self, chunks: list[Chunk]):
        self._lock = threading.RLock()
        self.chunks: list[Chunk] = []
        self.bm25: BM25Index | None = None
        self.vectorizer: TfidfVectorizer | None = None
        self.matrix = None
        self.rebuild(chunks)

    def rebuild(self, chunks: list[Chunk]) -> None:
        with self._lock:
            self.chunks = list(chunks)
            weighted = [f"{c.title} {c.title} {c.heading} {c.heading} {c.text}" for c in self.chunks]
            self.bm25 = BM25Index(weighted)
            self.vectorizer = TfidfVectorizer(
                analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, norm="l2", lowercase=True
            )
            self.matrix = self.vectorizer.fit_transform(weighted) if weighted else None

    def _rank_bm25(self, query: str) -> tuple[np.ndarray, list[tuple[int, float]]]:
        scores = self.bm25.scores(query) if self.bm25 else np.zeros(len(self.chunks))
        ranked = sorted(((int(i), float(scores[i])) for i in range(len(scores)) if scores[i] > 0), key=lambda x: -x[1])
        return scores, ranked

    def _rank_vector(self, query: str) -> tuple[np.ndarray, list[tuple[int, float]]]:
        if self.vectorizer is None or self.matrix is None or not self.chunks:
            return np.zeros(len(self.chunks)), []
        qvec = self.vectorizer.transform([query])
        sims = (self.matrix @ qvec.T).toarray().ravel()
        ranked = sorted(((int(i), float(sims[i])) for i in range(len(sims)) if sims[i] > 0), key=lambda x: -x[1])
        return sims, ranked

    def search(self, query: str, mode: str = "hybrid", top_k: int = 5) -> list[dict[str, Any]]:
        with self._lock:
            expanded_query = expand_query(query)
            bm_scores, bm_ranked = self._rank_bm25(expanded_query)
            vec_scores, vec_ranked = self._rank_vector(expanded_query)
            if mode == "bm25":
                order = bm_ranked[:top_k]
            elif mode == "vector":
                order = vec_ranked[:top_k]
            elif mode == "hybrid":
                rrf: dict[int, float] = defaultdict(float)
                for rank, (idx, _) in enumerate(bm_ranked[:40], start=1):
                    rrf[idx] += 0.25 / (60 + rank)
                for rank, (idx, _) in enumerate(vec_ranked[:40], start=1):
                    rrf[idx] += 0.75 / (60 + rank)
                # Keep the raw-score evidence in the final ordering as a tie breaker.
                order = sorted(
                    rrf.items(),
                    key=lambda kv: (-kv[1], -float(bm_scores[kv[0]]), -float(vec_scores[kv[0]]), kv[0]),
                )[:top_k]
            else:
                raise ValueError(f"Unknown retrieval mode: {mode}")

            results: list[dict[str, Any]] = []
            for idx, score in order:
                chunk = self.chunks[idx]
                results.append(
                    {
                        "chunk_id": chunk.chunk_id,
                        "doc_id": chunk.doc_id,
                        "title": chunk.title,
                        "category": chunk.category,
                        "heading": chunk.heading,
                        "text": chunk.text,
                        "source": chunk.source,
                        "scores": {
                            "bm25": round(float(bm_scores[idx]), 4),
                            "vector": round(float(vec_scores[idx]), 4),
                            "hybrid": round(float(score), 6),
                        },
                    }
                )
            return results


def best_score(search_results: list[dict[str, Any]], mode: str = "hybrid") -> dict[str, float]:
    if not search_results:
        return {"bm25": 0.0, "vector": 0.0, "hybrid": 0.0}
    top = search_results[0]["scores"]
    return {"bm25": float(top["bm25"]), "vector": float(top["vector"]), "hybrid": float(top["hybrid"])}
