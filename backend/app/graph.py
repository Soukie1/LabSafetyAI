from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .config import GRAPH_FILE
from .retriever import tokenize

TYPE_LABELS = {
    "category": "物质/设备类别",
    "chemical": "化学品/低温物质",
    "hazard": "危险特性",
    "ppe": "个体防护",
    "equipment": "设备与设施",
    "waste": "废物类别",
    "emergency": "应急处置",
    "guideline": "操作要点",
}


class GraphService:
    """Ontology-backed knowledge graph with forward-chaining closure and symbolic QA helpers."""

    def __init__(self, path: Path = GRAPH_FILE):
        self.path = Path(path)
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.schema = raw["schema"]
        self.nodes: list[dict[str, Any]] = raw["nodes"]
        self.nodes_by_id: dict[str, dict[str, Any]] = {n["id"]: n for n in self.nodes}
        self.type_labels: dict[str, str] = {k: v for k, v in TYPE_LABELS.items()}
        self.relation_labels: dict[str, str] = {
            key: value["label"] for key, value in self.schema["relation_types"].items()
        }
        self.inheritable = {
            key for key, value in self.schema["relation_types"].items() if value.get("inheritable")
        }
        self.base_edges: list[dict[str, Any]] = []
        for index, raw_edge in enumerate(raw["edges"], start=1):
            self.base_edges.append(
                {
                    "id": f"E{index:04d}",
                    "source": raw_edge["source"],
                    "target": raw_edge["target"],
                    "relation": raw_edge["relation"],
                    "evidence": [raw_edge.get("evidence", "")],
                    "derived": False,
                    "via": [],
                }
            )
        self.edges_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._compute_closure()
        self.closure_edges = list(self.edges_by_key.values())
        self._alias_index = self._build_alias_index()
        self._cached_base_graph = self._build_graph_payload(include_derived=False)

    # ------------------------------------------------------------------ closure
    def _compute_closure(self) -> None:
        """Semi-naive forward chaining for is-a inheritance and incompatibility symmetry."""
        edges: dict[tuple[str, str, str], dict[str, Any]] = {}
        next_id = len(self.base_edges) + 1
        for edge in self.base_edges:
            key = (edge["source"], edge["relation"], edge["target"])
            edges[key] = {
                **edge,
                "evidence": [e for e in edge["evidence"] if e],
            }

        while True:
            additions: dict[tuple[str, str, str], dict[str, Any]] = {}
            snapshot = list(edges.values())
            for isa in snapshot:
                if isa["relation"] != "is_a":
                    continue
                child, parent = isa["source"], isa["target"]
                for other in snapshot:
                    if other["source"] != parent:
                        continue
                    if other["relation"] not in self.inheritable:
                        continue
                    target = other["target"]
                    if child == target:
                        continue
                    key = (child, other["relation"], target)
                    if key in edges or key in additions:
                        continue
                    # The inherited fact is grounded in the rule's evidence; the is-a link is
                    # recorded in ``via`` for explainability without padding the citation list.
                    evidence = sorted(set(other["evidence"]))
                    via = [f"{child} is_a {parent}"]
                    via += other.get("via") or [f"{parent} {other['relation']} {target}"]
                    additions[key] = {
                        "id": f"E{next_id:04d}",
                        "source": child,
                        "target": target,
                        "relation": other["relation"],
                        "evidence": evidence,
                        "derived": True,
                        "via": via[:8],
                    }
                    next_id += 1
            for edge in snapshot:
                if edge["relation"] != "incompatible_with":
                    continue
                key = (edge["target"], "incompatible_with", edge["source"])
                if key in edges or key in additions:
                    continue
                additions[key] = {
                    "id": f"E{next_id:04d}",
                    "source": edge["target"],
                    "target": edge["source"],
                    "relation": "incompatible_with",
                    "evidence": list(edge["evidence"]),
                    "derived": True,
                    "via": (edge.get("via") or [f"{edge['source']} incompatible_with {edge['target']}"])
                    + ["对称规则"],
                }
                next_id += 1
            if not additions:
                break
            edges.update(additions)
        self.edges_by_key = edges

    # ------------------------------------------------------------------ lookup / serialization
    def _build_alias_index(self) -> list[tuple[str, str]]:
        entries: list[tuple[str, str]] = []
        for node in self.nodes:
            for alias in [node["name"], *node.get("aliases", [])]:
                alias = str(alias).strip().lower()
                if len(alias) >= 2:
                    entries.append((alias, node["id"]))
        entries.sort(key=lambda item: (-len(item[0]), item[0]))
        return entries

    def name(self, node_id: str) -> str:
        return self.nodes_by_id.get(node_id, {}).get("name", node_id)

    def link_entities(self, text: str) -> list[dict[str, Any]]:
        """Dictionary/alias based entity linker with longest-span-first overlap resolution."""
        lower = (text or "").lower()
        occupied = [False] * len(lower)
        found: list[tuple[int, str]] = []
        for alias, node_id in self._alias_index:
            start = 0
            while True:
                position = lower.find(alias, start)
                if position < 0:
                    break
                end = position + len(alias)
                if not any(occupied[position:end]):
                    for i in range(position, end):
                        occupied[i] = True
                    found.append((position, node_id))
                start = position + 1
        found.sort(key=lambda item: item[0])
        seen: set[str] = set()
        result: list[dict[str, Any]] = []
        for _, node_id in found:
            if node_id in seen:
                continue
            seen.add(node_id)
            node = self.nodes_by_id[node_id]
            result.append(
                {
                    "id": node["id"],
                    "name": node["name"],
                    "type": node["type"],
                    "type_name": self.type_labels.get(node["type"], node["type"]),
                }
            )
        return result

    def _build_graph_payload(self, include_derived: bool = False) -> dict[str, Any]:
        edges = self.closure_edges if include_derived else self.base_edges
        degree: Counter[str] = Counter()
        for edge in edges:
            degree[edge["source"]] += 1
            degree[edge["target"]] += 1
        nodes = []
        for node in self.nodes:
            item = {
                "id": node["id"],
                "name": node["name"],
                "type": node["type"],
                "type_name": self.type_labels.get(node["type"], node["type"]),
                "degree": degree[node["id"]],
            }
            if node["id"] == "M01":
                item["aliases"] = node.get("aliases", [])
            nodes.append(item)
        return {
            "nodes": nodes,
            "edges": edges,
            "type_labels": self.type_labels,
            "relation_labels": self.relation_labels,
            "include_derived": include_derived,
        }

    def graph_payload(self, include_derived: bool = False) -> dict[str, Any]:
        if include_derived:
            return self._build_graph_payload(include_derived=True)
        return self._cached_base_graph

    def node_details(self, node_id: str) -> dict[str, Any] | None:
        node = self.nodes_by_id.get(node_id)
        if not node:
            return None
        outgoing = [e for e in self.closure_edges if e["source"] == node_id]
        incoming = [e for e in self.closure_edges if e["target"] == node_id]
        # Prefer non-derived explanations; expose at most ~30 facts per direction.
        outgoing.sort(key=lambda e: (e["derived"], e["relation"], e["target"]))
        incoming.sort(key=lambda e: (e["derived"], e["relation"], e["source"]))
        simplify = lambda e, other: {
            "node_id": e[other],
            "node_name": self.name(e[other]),
            "relation": e["relation"],
            "relation_label": self.relation_labels.get(e["relation"], e["relation"]),
            "derived": e["derived"],
            "evidence": e["evidence"],
        }
        return {
            "id": node["id"],
            "name": node["name"],
            "type": node["type"],
            "type_name": self.type_labels.get(node["type"], node["type"]),
            "aliases": node.get("aliases", []),
            "outgoing": [simplify(e, "target") for e in outgoing[:40]],
            "incoming": [simplify(e, "source") for e in incoming[:30]],
            "outgoing_total": len(outgoing),
            "incoming_total": len(incoming),
        }

    def stats(self) -> dict[str, Any]:
        base_relation_counts = Counter(e["relation"] for e in self.base_edges)
        closure_relation_counts = Counter(e["relation"] for e in self.closure_edges)
        return {
            "nodes": len(self.nodes),
            "base_edges": len(self.base_edges),
            "derived_edges": len(self.closure_edges) - len(self.base_edges),
            "closure_edges": len(self.closure_edges),
            "schema_entity_types": len(self.schema["entity_types"]),
            "schema_relation_types": len(self.schema["relation_types"]),
            "nodes_by_type": dict(Counter(n["type"] for n in self.nodes)),
            "base_edges_by_relation": dict(base_relation_counts),
            "closure_edges_by_relation": dict(closure_relation_counts),
        }

    # ------------------------------------------------------------------ reasoning
    def _key(self, source: str, relation: str, target: str) -> tuple[str, str, str]:
        return (source, relation, target)

    def _out(self, subject: str, relation: str) -> list[dict[str, Any]]:
        found = [e for e in self.closure_edges if e["source"] == subject and e["relation"] == relation]
        found.sort(key=lambda e: (e["derived"], e["target"]))
        return found

    def _item(self, edge: dict[str, Any]) -> dict[str, Any]:
        target = self.nodes_by_id[edge["target"]]
        return {
            "id": target["id"],
            "name": target["name"],
            "type": target["type"],
            "type_name": self.type_labels.get(target["type"], target["type"]),
            "derived": edge["derived"],
            "evidence": edge["evidence"],
            "via": edge.get("via", []),
        }

    def _result(
        self,
        kind: str,
        title: str,
        relation: str,
        subject: dict[str, Any],
        items: list[dict[str, Any]],
        *,
        verdict: str | None = None,
        explanation: str | None = None,
    ) -> dict[str, Any]:
        evidence: list[str] = []
        for item in items:
            for doc in item.get("evidence", []):
                if doc and doc not in evidence:
                    evidence.append(doc)
        return {
            "kind": kind,
            "title": title,
            "relation": relation,
            "relation_label": self.relation_labels.get(relation, relation),
            "subject": {"id": subject["id"], "name": subject["name"], "type": subject["type"]},
            "items": items,
            "verdict": verdict,
            "explanation": explanation,
            "evidence": evidence,
            "derived": any(item.get("derived") for item in items),
        }

    def _subjects(self, question: str) -> list[dict[str, Any]]:
        return [
            entity for entity in self.link_entities(question)
            if entity["type"] in {"chemical", "category"}
        ]

    def _superclasses_with_evidence(self, node_id: str) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {node_id: []}
        for edge in self._out(node_id, "is_a"):
            result.setdefault(edge["target"], [])
            for doc in edge["evidence"]:
                if doc and doc not in result[edge["target"]]:
                    result[edge["target"]].append(doc)
        return result

    def _conflict(self, first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any] | None:
        if not self.edges_by_key.get(self._key(first["id"], "incompatible_with", second["id"])) and not self.edges_by_key.get(
            self._key(second["id"], "incompatible_with", first["id"])
        ):
            return None
        sup_a = self._superclasses_with_evidence(first["id"])
        sup_b = self._superclasses_with_evidence(second["id"])
        # Find the most explanatory rule whose antecedents are subsumed by the two entities.
        candidates: list[tuple[int, str, str, dict[str, Any]]] = []
        for ca in sup_a:
            for cb in sup_b:
                for x, y in ((ca, cb), (cb, ca)):
                    key = self._key(x, "incompatible_with", y)
                    edge = self.edges_by_key.get(key)
                    if edge and (ca != cb):
                        # Prefer category-level rules (shortest names are not reliable, so use explicit preference).
                        score = (0 if self.nodes_by_id[x]["type"] == "category" else 10) + (
                            0 if self.nodes_by_id[y]["type"] == "category" else 10
                        )
                        candidates.append((score, x, y, edge))
        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        _, rule_left, rule_right, rule_edge = candidates[0]
        evidence: list[str] = list(rule_edge["evidence"])
        left_text = rule_left if rule_left == first["id"] else f"{self.name(rule_left)}（{self.name(first['id'])}所属类别）"
        right_text = rule_right if rule_right == second["id"] else f"{self.name(rule_right)}（{self.name(second['id'])}所属类别）"
        explanation = (
            f"推理链：{first['name']} 属于 {self.name(rule_left)}；{second['name']} 属于 {self.name(rule_right)}；"
            f"知识图谱显式规则“{self.name(rule_left)} 与 {self.name(rule_right)} 禁混存”"
            f"经类别继承与对称性规则，推出“{first['name']} 与 {second['name']} 禁混存”。"
        )
        if rule_left == first["id"] and rule_right == second["id"]:
            explanation = f"知识图谱显式规则：{first['name']} 与 {second['name']} 禁混存。"
        return {
            "left": first,
            "right": second,
            "rule_left": rule_left,
            "rule_right": rule_right,
            "evidence": evidence,
            "explanation": explanation,
            "derived": not (
                rule_left == first["id"] and rule_right == second["id"] and not rule_edge["derived"]
            ),
        }

    def reason(self, question: str, intent: str) -> list[dict[str, Any]]:
        """Run intent-conditioned symbolic reasoning over the materialized closure."""
        subjects = self._subjects(question)
        if not subjects:
            return []
        results: list[dict[str, Any]] = []

        if intent == "hazard":
            for subject in subjects:
                items = [self._item(e) for e in self._out(subject["id"], "has_hazard")]
                if items:
                    results.append(self._result("hazard", f"{subject['name']}的危险特性", "has_hazard", subject, items))
        elif intent == "ppe":
            for subject in subjects:
                items = [self._item(e) for e in self._out(subject["id"], "requires_ppe")]
                if items:
                    results.append(self._result("ppe", f"{subject['name']}的个体防护", "requires_ppe", subject, items))
        elif intent == "storage":
            if len(subjects) >= 2:
                seen_pairs: set[tuple[str, str]] = set()
                for i, first in enumerate(subjects):
                    for second in subjects[i + 1:]:
                        key = tuple(sorted((first["id"], second["id"])))
                        if key in seen_pairs:
                            continue
                        seen_pairs.add(key)
                        conflict = self._conflict(first, second)
                        if conflict:
                            item = {
                                "id": second["id"],
                                "name": second["name"],
                                "type": second["type"],
                                "type_name": self.type_labels.get(second["type"], second["type"]),
                                "derived": conflict["derived"],
                                "evidence": conflict["evidence"],
                                "via": conflict["explanation"],
                            }
                            results.append(
                                self._result(
                                    "storage_conflict",
                                    f"{first['name']} × {second['name']} 相容性推理",
                                    "incompatible_with",
                                    first,
                                    [item],
                                    verdict="不可同柜、同托盘或紧邻混存",
                                    explanation=conflict["explanation"],
                                )
                            )
                        else:
                            results.append(
                                {
                                    "kind": "storage_unknown",
                                    "title": f"{first['name']} × {second['name']} 相容性推理",
                                    "relation": "incompatible_with",
                                    "relation_label": "禁混存",
                                    "subject": {"id": first["id"], "name": first["name"], "type": first["type"]},
                                    "items": [],
                                    "verdict": "未发现显式禁配规则，但不能据此判定可以混存",
                                    "explanation": "图谱未覆盖该组合的显式规则，应进一步查阅SDS和学校储存规范。",
                                    "evidence": [],
                                    "derived": False,
                                }
                            )
            else:
                for subject in subjects:
                    incompatible = [self._item(e) for e in self._out(subject["id"], "incompatible_with")]
                    if incompatible:
                        results.append(
                            self._result(
                                "storage_rule",
                                f"{subject['name']}的储存禁配",
                                "incompatible_with",
                                subject,
                                incompatible,
                            )
                        )
                    equipment = [self._item(e) for e in self._out(subject["id"], "uses_equipment")]
                    if equipment:
                        results.append(
                            self._result("storage_equipment", f"{subject['name']}的储存/防护设施", "uses_equipment", subject, equipment)
                        )
                    guidelines = [self._item(e) for e in self._out(subject["id"], "has_guideline")]
                    if guidelines:
                        results.append(self._result("guideline", f"{subject['name']}的储存与操作要点", "has_guideline", subject, guidelines))
                # Put the facts that directly mention the user's scenario (e.g. 冰箱) first.
                q_tokens = {t for t in tokenize(question) if len(t) >= 2}
                def _relevance(result: dict[str, Any]) -> int:
                    text = result["title"] + " " + " ".join(item["name"] for item in result["items"])
                    return -sum(1 for token in q_tokens if token in text)
                results.sort(key=_relevance)
        elif intent == "emergency":
            if any(word in question for word in ("泄漏", "泄漏量", "漏出", "漏了", "洒出", "洒落", "溢出")):
                relation = "spill_action"
            elif any(word in question for word in ("着火", "火灾", "起火", "灭火", "燃烧")):
                relation = "fire_action"
            else:
                relation = "first_aid"
            eye_related = any(word in question for word in ("眼睛", "眼部", "入眼", "眼里", "眼内"))
            for subject in subjects:
                items = [self._item(e) for e in self._out(subject["id"], relation)]
                if relation == "first_aid":
                    if eye_related:
                        items = [item for item in items if item["id"] != "R01" and (item["id"] != "R08")]
                    else:
                        items = [item for item in items if item["id"] != "R07"]
                if items:
                    title_relation = {
                        "first_aid": "急救措施",
                        "spill_action": "泄漏处置",
                        "fire_action": "火灾应对",
                    }[relation]
                    results.append(
                        self._result(relation, f"{subject['name']}的{title_relation}", relation, subject, items)
                    )
        elif intent == "waste":
            for subject in subjects:
                items = [self._item(e) for e in self._out(subject["id"], "dispose_as")]
                if items:
                    results.append(self._result("waste", f"{subject['name']}的废物归类", "dispose_as", subject, items))
                guidelines = [self._item(e) for e in self._out(subject["id"], "has_guideline")]
                if guidelines:
                    results.append(self._result("guideline", f"{subject['name']}的废物处置要点", "has_guideline", subject, guidelines))
        elif intent == "equipment":
            for subject in subjects:
                equipment = [self._item(e) for e in self._out(subject["id"], "uses_equipment")]
                if equipment:
                    results.append(
                        self._result("equipment", f"{subject['name']}涉及的设备与设施", "uses_equipment", subject, equipment)
                    )
                guidelines = [self._item(e) for e in self._out(subject["id"], "has_guideline")]
                if guidelines:
                    results.append(self._result("guideline", f"{subject['name']}的操作要点", "has_guideline", subject, guidelines))
        return results
