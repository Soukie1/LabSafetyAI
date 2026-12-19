from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, asdict
from typing import Any

from .config import CORPUS_FILE
from .database import Database


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    category: str
    heading: str
    text: str
    source: str
    custom: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _custom_sections(content: str) -> list[dict[str, str]]:
    """Split an uploaded text into headed sections or paragraph groups."""
    content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not content:
        return []
    lines = content.split("\n")
    sections: list[dict[str, str]] = []
    heading: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        text = "\n".join(buffer).strip()
        if text:
            sections.append({"heading": heading or "补充资料", "text": text})
        buffer.clear()

    for line in lines:
        matched = re.match(r"^#{1,4}\s+(.+?)\s*$", line)
        if matched:
            if heading is not None or buffer:
                flush()
            heading = matched.group(1).strip()
        else:
            buffer.append(line)
    flush()

    if sections and any(sec["heading"] != "补充资料" for sec in sections):
        return sections

    # No markdown heading: split by paragraphs into ~420-character chunks.
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
    if not paragraphs:
        return [{"heading": "补充资料", "text": content}]
    grouped: list[dict[str, str]] = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n{paragraph}".strip()
        if current and len(candidate) > 420:
            grouped.append({"heading": f"补充资料（{len(grouped) + 1}）", "text": current})
            current = paragraph
        else:
            current = candidate
    if current:
        grouped.append({"heading": f"补充资料（{len(grouped) + 1}）", "text": current})
    return grouped


class CorpusStore:
    """Loads the curated corpus and admin-uploaded documents into retrievable chunks."""

    def __init__(self, database: Database, corpus_file=CORPUS_FILE):
        self.database = database
        self.corpus_file = corpus_file
        self._lock = threading.RLock()
        self.docs: list[dict[str, Any]] = []
        self.chunks: list[Chunk] = []
        self.reload()

    def reload(self) -> None:
        with self._lock:
            docs = json.loads(self.corpus_file.read_text(encoding="utf-8"))
            docs = [dict(d) | {"custom": False} for d in docs]
            for custom in self.database.list_custom_documents():
                docs.append(
                    {
                        "id": custom["id"],
                        "title": custom["title"],
                        "category": custom["category"],
                        "source": custom["source"],
                        "created_at": custom["created_at"],
                        "custom": True,
                        "sections": _custom_sections(custom["content"]),
                    }
                )
            chunks: list[Chunk] = []
            for doc in docs:
                for index, section in enumerate(doc.get("sections", []), start=1):
                    chunks.append(
                        Chunk(
                            chunk_id=f"{doc['id']}-{index:02d}",
                            doc_id=doc["id"],
                            title=doc["title"],
                            category=doc.get("category", "未分类"),
                            heading=section.get("heading", doc["title"]),
                            text=section.get("text", "").strip(),
                            source=doc.get("source", ""),
                            custom=bool(doc.get("custom")),
                        )
                    )
            self.docs = docs
            self.chunks = [c for c in chunks if c.text]

    def list_documents(self) -> list[dict[str, Any]]:
        with self._lock:
            docs = list(self.docs)
        result = []
        for doc in docs:
            text = " ".join(section.get("text", "") for section in doc.get("sections", []))
            result.append(
                {
                    "id": doc["id"],
                    "title": doc["title"],
                    "category": doc.get("category", "未分类"),
                    "source": doc.get("source", ""),
                    "section_count": len(doc.get("sections", [])),
                    "char_count": len(text),
                    "preview": text[:92] + ("…" if len(text) > 92 else ""),
                    "custom": bool(doc.get("custom")),
                }
            )
        return result

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self._lock:
            for doc in self.docs:
                if doc["id"] == doc_id:
                    return doc
        return None

    def categories(self) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        for doc in self.list_documents():
            counts[doc["category"]] = counts.get(doc["category"], 0) + 1
        return [{"name": k, "count": v} for k, v in counts.items()]

    def stats(self) -> dict[str, Any]:
        docs = self.list_documents()
        with self._lock:
            chunks = list(self.chunks)
        return {
            "documents": len(docs),
            "builtin_documents": sum(1 for d in docs if not d["custom"]),
            "custom_documents": sum(1 for d in docs if d["custom"]),
            "chunks": len(chunks),
            "characters": sum(len(c.text) for c in chunks),
            "categories": self.categories(),
        }
