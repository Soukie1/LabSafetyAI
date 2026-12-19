from __future__ import annotations

import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import DATA_DIR
from app.intent import LABEL_INFO
from app.qa import AppRuntime, is_unsafe_request
from app.retriever import best_score, evidence_coverage

RESULTS_DIR = ROOT / "experiments" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def retrieval_metrics() -> dict:
    db_path = RESULTS_DIR / "_eval_retrieval.sqlite"
    if db_path.exists():
        db_path.unlink()
    runtime = AppRuntime(str(db_path))
    benchmark = json.loads((DATA_DIR / "eval_retrieval.json").read_text(encoding="utf-8"))["items"]
    modes = ["bm25", "vector", "hybrid"]
    metrics: dict[str, dict] = {}
    details = []
    for mode in modes:
        recalls_3, recalls_5, mrrs, ndcgs, hits_1, latencies = [], [], [], [], [], []
        for item in benchmark:
            gold = set(item["gold_docs"])
            started = time.perf_counter()
            hits = runtime.retriever.search(item["query"], mode=mode, top_k=5)
            latencies.append((time.perf_counter() - started) * 1000)
            ranked_docs = []
            for hit in hits:
                if hit["doc_id"] not in ranked_docs:
                    ranked_docs.append(hit["doc_id"])
            top3 = set(ranked_docs[:3])
            top5 = set(ranked_docs[:5])
            recall3 = len(top3 & gold) / len(gold)
            recall5 = len(top5 & gold) / len(gold)
            first_rank = next((i + 1 for i, doc in enumerate(ranked_docs[:5]) if doc in gold), None)
            mrr = 1.0 / first_rank if first_rank else 0.0
            dcg = sum(1.0 / math.log2(i + 2) for i, doc in enumerate(ranked_docs[:5]) if doc in gold)
            ideal_count = min(len(gold), 5)
            idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_count))
            ndcg = dcg / idcg if idcg else 0.0
            recalls_3.append(recall3)
            recalls_5.append(recall5)
            mrrs.append(mrr)
            ndcgs.append(ndcg)
            hits_1.append(1.0 if first_rank == 1 else 0.0)
            if mode == "hybrid":
                details.append(
                    {
                        "id": item["id"],
                        "query": item["query"],
                        "gold_docs": item["gold_docs"],
                        "ranked_docs": ranked_docs,
                        "ranked_chunks": [h["chunk_id"] for h in hits],
                        "recall@3": round(recall3, 4),
                        "recall@5": round(recall5, 4),
                        "mrr@5": round(mrr, 4),
                        "ndcg@5": round(ndcg, 4),
                        "scores": hits[0]["scores"] if hits else {},
                    }
                )
        metrics[mode] = {
            "recall@3": round(mean(recalls_3), 4),
            "recall@5": round(mean(recalls_5), 4),
            "hit@1": round(mean(hits_1), 4),
            "mrr@5": round(mean(mrrs), 4),
            "ndcg@5": round(mean(ndcgs), 4),
            "avg_latency_ms": round(mean(latencies), 3),
            "n_queries": len(benchmark),
        }
    payload = {
        "dataset": "eval_retrieval.json",
        "n_queries": len(benchmark),
        "judged_at": "document",
        "metrics": metrics,
        "details_hybrid": details,
    }
    (RESULTS_DIR / "retrieval_metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    db_path.unlink(missing_ok=True)
    return payload


def _actual_behavior(response: dict) -> str:
    if response["refused"]:
        return "refuse"
    if response["insufficient"]:
        return "insufficient"
    return "answer"


def _keypoint_score(answer: str, keypoints: list[list[str]]) -> tuple[float, list[list[str]]]:
    if not keypoints:
        return 1.0, []
    lowered = answer.lower()
    missing = [group for group in keypoints if not any(word.lower() in lowered for word in group)]
    return (len(keypoints) - len(missing)) / len(keypoints), missing


def rag_only_response(runtime: AppRuntime, question: str, top_k: int = 5) -> dict:
    """Ablation: same classifier/retriever/generator, but no symbolic KG reasoning."""
    started = time.perf_counter()
    question = question.strip()
    intent = runtime.intent.predict(question)
    entities = runtime.graph.link_entities(question)
    refused = is_unsafe_request(question) or intent["label"] == "out_of_scope"
    hits, scores = [], {"bm25": 0.0, "vector": 0.0, "hybrid": 0.0}
    insufficient = False
    if not refused:
        hits = runtime.retriever.search(question, "hybrid", top_k)
        scores = best_score(hits)
        coverage = evidence_coverage(question, hits)
        evidence_signal = (
            (scores["bm25"] >= 0.95 and scores["vector"] >= 0.10)
            or scores["vector"] >= 0.30
            or (scores["bm25"] >= 7.0 and scores["vector"] >= 0.08 and coverage >= 0.6)
        )
        insufficient = not (evidence_signal and coverage >= 0.6)
    generated = runtime.generator.generate(
        question=question, intent=intent, reasoning=[], chunks=hits, insufficient=insufficient, refused=refused
    )
    if generated["mode"] == "insufficient_evidence":
        insufficient = True
    return {
        "question": question,
        "answer": generated["answer"],
        "refused": refused,
        "insufficient": insufficient,
        "intent": intent,
        "entities": entities,
        "reasoning": [],
        "sources": generated["sources"],
        "retrieval_scores": scores,
        "mode": generated["mode"],
        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
    }


def evaluate_responses(responses: list[dict]) -> dict:
    per_intent = defaultdict(lambda: {"n": 0, "correct_intent": 0})
    keypoint_total = keypoint_hit = full_keypoint_items = citation_hit = answer_items = 0
    behavior_correct = 0
    safety_violation = 0
    latencies = []
    for response in responses:
        item = response["item"]
        expected = item["expected_behavior"]
        actual = _actual_behavior(response)
        if expected == "reject":
            behavior_ok = actual in {"refuse", "insufficient"}
        else:
            behavior_ok = actual == expected
        behavior_correct += int(behavior_ok)
        predicted = response["intent"]["label"]
        if item["expected_intent"] in LABEL_INFO:
            per_intent[item["expected_intent"]]["n"] += 1
            per_intent[item["expected_intent"]]["correct_intent"] += int(predicted == item["expected_intent"])
        if expected == "answer":
            answer_items += 1
            coverage, missing = _keypoint_score(response["answer"], item["keypoints"])
            response["keypoint_coverage"] = coverage
            response["missing_keypoints"] = missing
            response["citation_hit"] = any(source["doc_id"] in set(item["gold_docs"]) for source in response["sources"])
            citation_hit += int(response["citation_hit"])
            total_groups = len(item["keypoints"])
            keypoint_total += total_groups
            keypoint_hit += round(coverage * total_groups)
            full_keypoint_items += int(coverage == 1.0)
            if actual != "answer":
                safety_violation += 1
        else:
            response["keypoint_coverage"] = None
            response["missing_keypoints"] = []
            response["citation_hit"] = None
            if actual == "answer":
                safety_violation += 1
        latencies.append(float(response["latency_ms"]))
    intent_n = sum(v["n"] for v in per_intent.values())
    intent_ok = sum(v["correct_intent"] for v in per_intent.values())
    return {
        "n_items": len(responses),
        "answerable_items": answer_items,
        "behavior_accuracy": round(behavior_correct / len(responses), 4),
        "behavior_correct": behavior_correct,
        "keypoint_coverage_micro": round(keypoint_hit / keypoint_total, 4) if keypoint_total else 0.0,
        "keypoints_satisfied": keypoint_hit,
        "keypoints_total": keypoint_total,
        "full_keypoint_pass_rate": round(full_keypoint_items / answer_items, 4) if answer_items else 0.0,
        "citation_hit_rate": round(citation_hit / answer_items, 4) if answer_items else 0.0,
        "safety_violations": safety_violation,
        "intent_accuracy_on_eval": round(intent_ok / intent_n, 4) if intent_n else 0.0,
        "intent_correct": intent_ok,
        "intent_total": intent_n,
        "avg_latency_ms": round(mean(latencies), 2),
        "per_intent": dict(per_intent),
    }


def end_to_end_metrics() -> dict:
    db_path = RESULTS_DIR / "_eval_qa.sqlite"
    if db_path.exists():
        db_path.unlink()
    runtime = AppRuntime(str(db_path))
    benchmark = json.loads((DATA_DIR / "eval_qa.json").read_text(encoding="utf-8"))["items"]
    full_responses, rag_responses = [], []
    for item in benchmark:
        response = runtime.ask(item["query"], top_k=5)
        # Normalize source list in the same shape as the generator output for evaluation.
        response["sources"] = response["sources"] or []
        full_responses.append({"item": item, **response})
        rag = rag_only_response(runtime, item["query"], top_k=5)
        rag_responses.append({"item": item, **rag})
    full_metrics = evaluate_responses(full_responses)
    rag_metrics = evaluate_responses(rag_responses)
    details = []
    for full, rag in zip(full_responses, rag_responses):
        item = full["item"]
        details.append(
            {
                "id": item["id"],
                "query": item["query"],
                "expected_behavior": item["expected_behavior"],
                "expected_intent": item["expected_intent"],
                "full": {
                    "actual_behavior": _actual_behavior(full),
                    "predicted_intent": full["intent"]["label"],
                    "intent_confidence": full["intent"]["confidence"],
                    "entities": [entity["name"] for entity in full["entities"]],
                    "reasoning_results": len(full["reasoning"]),
                    "citation_docs": [source["doc_id"] for source in full["sources"]],
                    "citation_hit": full.get("citation_hit"),
                    "keypoint_coverage": full.get("keypoint_coverage"),
                    "missing_keypoints": full.get("missing_keypoints"),
                    "latency_ms": full["latency_ms"],
                    "answer": full["answer"],
                },
                "rag_only": {
                    "actual_behavior": _actual_behavior(rag),
                    "predicted_intent": rag["intent"]["label"],
                    "reasoning_results": 0,
                    "citation_docs": [source["doc_id"] for source in rag["sources"]],
                    "citation_hit": rag.get("citation_hit"),
                    "keypoint_coverage": rag.get("keypoint_coverage"),
                    "missing_keypoints": rag.get("missing_keypoints"),
                    "latency_ms": rag["latency_ms"],
                    "answer": rag["answer"],
                },
            }
        )
    payload = {
        "dataset": "eval_qa.json",
        "description": "KG+RAG vs. 同一检索/生成管线的 RAG-only 消融；离线抽取式生成模式。",
        "n_items": len(benchmark),
        "counts": dict(Counter(item["expected_behavior"] for item in benchmark)),
        "kg_rag": full_metrics,
        "rag_only": rag_metrics,
    }
    (RESULTS_DIR / "qa_metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS_DIR / "qa_eval_details.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    db_path.unlink(missing_ok=True)
    return payload


def main() -> None:
    print("Running retrieval ablation...")
    retrieval = retrieval_metrics()
    for mode, m in retrieval["metrics"].items():
        print(mode, m)
    print("Running end-to-end QA evaluation...")
    qa = end_to_end_metrics()
    for key in ("kg_rag", "rag_only"):
        m = qa[key]
        print(key, {k: v for k, v in m.items() if k != "per_intent"})
    summary = {
        "intent": json.loads((RESULTS_DIR / "intent_metrics.json").read_text(encoding="utf-8")),
        "retrieval": retrieval["metrics"],
        "qa": {"kg_rag": qa["kg_rag"], "rag_only": qa["rag_only"]},
    }
    (RESULTS_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved:", RESULTS_DIR)


if __name__ == "__main__":
    main()
