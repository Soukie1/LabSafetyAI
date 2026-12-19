from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import DB_PATH

TZ = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


class Database:
    """Small SQLite persistence layer for conversations, feedback and uploaded documents."""

    def __init__(self, path: str | Path = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.path), timeout=20)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        return con

    def _init_schema(self) -> None:
        with self._lock:
            con = self._connect()
            try:
                con.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS conversations (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        conversation_id TEXT NOT NULL,
                        role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                        content TEXT NOT NULL,
                        meta TEXT,
                        created_at TEXT NOT NULL,
                        latency_ms REAL DEFAULT 0,
                        intent TEXT,
                        refused INTEGER DEFAULT 0,
                        insufficient INTEGER DEFAULT 0,
                        mode TEXT,
                        feedback INTEGER,
                        FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, id);
                    CREATE TABLE IF NOT EXISTS custom_documents (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        category TEXT NOT NULL,
                        source TEXT NOT NULL,
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )
                con.commit()
            finally:
                con.close()

    # ------------------------------------------------------------------ conversations
    def create_conversation(self, title: str) -> dict[str, Any]:
        cid = "conv-" + uuid.uuid4().hex[:12]
        timestamp = now_iso()
        title = (title or "新的安全问答").strip()[:36] or "新的安全问答"
        with self._lock:
            con = self._connect()
            try:
                con.execute(
                    "INSERT INTO conversations(id,title,created_at,updated_at) VALUES(?,?,?,?)",
                    (cid, title, timestamp, timestamp),
                )
                con.commit()
            finally:
                con.close()
        return {"id": cid, "title": title, "created_at": timestamp, "updated_at": timestamp}

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with self._lock:
            con = self._connect()
            try:
                row = con.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
                return dict(row) if row else None
            finally:
                con.close()

    def list_conversations(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute(
                    """
                    SELECT c.*, 
                           (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count,
                           (SELECT content FROM messages m WHERE m.conversation_id=c.id AND m.role='user' ORDER BY m.id DESC LIMIT 1) AS last_question
                    FROM conversations c
                    ORDER BY c.updated_at DESC, c.rowid DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                con.close()

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._lock:
            con = self._connect()
            try:
                cur = con.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
                con.commit()
                return cur.rowcount > 0
            finally:
                con.close()

    # ------------------------------------------------------------------ messages
    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        *,
        meta: dict[str, Any] | None = None,
        latency_ms: float = 0,
        intent: str | None = None,
        refused: bool = False,
        insufficient: bool = False,
        mode: str | None = None,
    ) -> int:
        timestamp = now_iso()
        with self._lock:
            con = self._connect()
            try:
                cur = con.execute(
                    """
                    INSERT INTO messages(conversation_id,role,content,meta,created_at,latency_ms,intent,refused,insufficient,mode)
                    VALUES(?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        conversation_id,
                        role,
                        content,
                        json.dumps(meta, ensure_ascii=False) if meta is not None else None,
                        timestamp,
                        round(float(latency_ms), 2),
                        intent,
                        int(refused),
                        int(insufficient),
                        mode,
                    ),
                )
                con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (timestamp, conversation_id))
                con.commit()
                return int(cur.lastrowid)
            finally:
                con.close()

    def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute(
                    "SELECT * FROM messages WHERE conversation_id=? ORDER BY id ASC", (conversation_id,)
                ).fetchall()
                result: list[dict[str, Any]] = []
                for row in rows:
                    item = dict(row)
                    item["meta"] = json.loads(item["meta"]) if item["meta"] else None
                    item["refused"] = bool(item["refused"])
                    item["insufficient"] = bool(item["insufficient"])
                    result.append(item)
                return result
            finally:
                con.close()

    def set_feedback(self, message_id: int, rating: int) -> dict[str, Any] | None:
        if rating not in (-1, 0, 1):
            raise ValueError("rating must be -1, 0 or 1")
        with self._lock:
            con = self._connect()
            try:
                row = con.execute("SELECT id, role FROM messages WHERE id=?", (message_id,)).fetchone()
                if not row or row["role"] != "assistant":
                    return None
                con.execute("UPDATE messages SET feedback=? WHERE id=?", (rating, message_id))
                con.commit()
                return {"message_id": message_id, "feedback": rating}
            finally:
                con.close()

    # ------------------------------------------------------------------ custom documents
    def next_document_id(self) -> str:
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute("SELECT id FROM custom_documents").fetchall()
                nums = []
                for r in rows:
                    value = str(r["id"])
                    if value.startswith("U") and value[1:].isdigit():
                        nums.append(int(value[1:]))
                return f"U{(max(nums) if nums else 0) + 1:02d}"
            finally:
                con.close()

    def add_custom_document(self, title: str, category: str, source: str, content: str) -> dict[str, Any]:
        doc_id = self.next_document_id()
        timestamp = now_iso()
        with self._lock:
            con = self._connect()
            try:
                con.execute(
                    "INSERT INTO custom_documents(id,title,category,source,content,created_at) VALUES(?,?,?,?,?,?)",
                    (doc_id, title, category, source, content, timestamp),
                )
                con.commit()
            finally:
                con.close()
        return {
            "id": doc_id,
            "title": title,
            "category": category,
            "source": source,
            "content": content,
            "created_at": timestamp,
            "custom": True,
        }

    def list_custom_documents(self) -> list[dict[str, Any]]:
        with self._lock:
            con = self._connect()
            try:
                rows = con.execute("SELECT * FROM custom_documents ORDER BY id").fetchall()
                return [dict(r) | {"custom": True} for r in rows]
            finally:
                con.close()

    def delete_custom_document(self, doc_id: str) -> bool:
        with self._lock:
            con = self._connect()
            try:
                cur = con.execute("DELETE FROM custom_documents WHERE id=?", (doc_id,))
                con.commit()
                return cur.rowcount > 0
            finally:
                con.close()

    # ------------------------------------------------------------------ analytics
    def analytics(self) -> dict[str, Any]:
        today = datetime.now(TZ).date()
        days = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
        with self._lock:
            con = self._connect()
            try:
                assistant_rows = [dict(r) for r in con.execute(
                    "SELECT id,content,meta,created_at,latency_ms,intent,refused,insufficient,mode,feedback FROM messages WHERE role='assistant' ORDER BY id"
                ).fetchall()]
                user_rows = [dict(r) for r in con.execute(
                    "SELECT content,created_at FROM messages WHERE role='user'"
                ).fetchall()]
                top_rows = con.execute(
                    "SELECT content, COUNT(*) AS count FROM messages WHERE role='user' GROUP BY content ORDER BY count DESC, MAX(id) DESC LIMIT 6"
                ).fetchall()
            finally:
                con.close()

        intent_counts: dict[str, int] = {}
        feedback_up = feedback_down = refused = insufficient = 0
        latency_values: list[float] = []
        by_day: dict[str, dict[str, int]] = {d: {"questions": 0, "positive": 0} for d in days}
        for row in assistant_rows:
            label = row.get("intent") or "unknown"
            intent_counts[label] = intent_counts.get(label, 0) + 1
            refused += int(row.get("refused") or 0)
            insufficient += int(row.get("insufficient") or 0)
            latency_values.append(float(row.get("latency_ms") or 0))
            fb = row.get("feedback")
            if fb == 1:
                feedback_up += 1
                if row["created_at"][:10] in by_day:
                    by_day[row["created_at"][:10]]["positive"] += 1
            elif fb == -1:
                feedback_down += 1
        for row in user_rows:
            day = row["created_at"][:10]
            if day in by_day:
                by_day[day]["questions"] += 1
        rate = (feedback_up / (feedback_up + feedback_down) * 100) if (feedback_up + feedback_down) else 0.0
        return {
            "usage": {
                "total_questions": len(user_rows),
                "today_questions": sum(1 for r in user_rows if r["created_at"][:10] == today.isoformat()),
                "feedback_up": feedback_up,
                "feedback_down": feedback_down,
                "positive_rate": round(rate, 1),
                "refused": refused,
                "insufficient": insufficient,
                "avg_latency_ms": round(sum(latency_values) / len(latency_values), 1) if latency_values else 0.0,
            },
            "intent_distribution": [
                {"intent": k, "count": v} for k, v in sorted(intent_counts.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "trend": [{"date": d, **by_day[d]} for d in days],
            "top_questions": [dict(r) for r in top_rows],
        }
