"""Populate the local demo database with clearly-labelled, reproducible demo interactions.

These records are for UI demonstration only and are NOT part of the academic evaluation.
Use ``python backend/scripts/seed_demo.py`` from the project root with the project dependencies.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import ARTIFACT_DIR, DB_PATH
from app.database import TZ
from app.qa import AppRuntime

# (days ago, list of conversations); each turn = (question, feedback or None)
SCHEDULE = [
    (6, [
        [("浓硫酸和氢氧化钠能放在一起吗？", 1), ("浓硫酸溅到皮肤上应该怎么处理？", 1)],
        [("氧气瓶和乙炔瓶可以放在一起吗？", 1), ("乙炔着火应该用什么灭火器？", None)],
    ]),
    (5, [
        [("操作氢氟酸需要哪些个体防护？", 1), ("氢氟酸碰到手没有明显疼痛还需要就医吗？", 1)],
        [("乙醚可以放在普通冰箱里吗？", 1), ("无水乙醚长期存放有什么危险？", None)],
    ]),
    (4, [
        [("浓硝酸应该怎么储存？", 1), ("浓盐酸和氢氧化钠可以混存吗？", None)],
        [("含卤有机废液应该怎样分类收集？", 1), ("二氯甲烷废液能倒入普通有机废液桶吗？", 1)],
        [("实验室里可以吃东西喝饮料吗？", None)],
    ]),
    (3, [
        [("通风橱怎么正确使用？", 1), ("通风橱报警了还能继续做实验吗？", None)],
        [("离心机突然剧烈振动该怎么做？", 1), ("使用离心机时能打开盖子吗？", 1)],
        [("乙醇废液属于哪类废物？", None), ("乙醚着火应该用什么灭火器？", 1)],
    ]),
    (2, [
        [("氢气泄漏有什么风险？", 1), ("氧气瓶沾到油脂会怎样？", 1)],
        [("误食甲醇应该催吐吗？", 1), ("甲醇对人体有哪些危害？", None)],
        [("液氦应该怎么保存？", -1)],
    ]),
    (1, [
        [("普通烘箱能烘含酒精的样品吗？", 1), ("防爆冰箱和普通冰箱有什么区别？", 1), ("马弗炉取坩埚应该怎样防护？", None)],
        [("安全培训没通过可以独立操作吗？", 1), ("实验室里可以吃东西喝饮料吗？", None), ("实验室可以带宠物吗？", None)],
        [("今天天气怎么样", None)],
    ]),
    (0, [
        [("浓硫酸和氢氧化钠能放在一起吗？", 1), ("操作氢氟酸需要哪些个体防护？", 1), ("浓硫酸溅到皮肤上应该怎么处理？", None)],
        [("含卤有机废液应该怎样分类收集？", 1), ("氧气瓶和乙炔瓶可以放在一起吗？", 1), ("乙醚可以放在普通冰箱里吗？", 1)],
        [("学校实验室周末开放到几点？", None)],
    ]),
]


def main() -> None:
    for suffix in ("", "-wal", "-shm"):
        target = Path(str(DB_PATH) + suffix)
        if target.exists():
            target.unlink()
    runtime = AppRuntime(str(DB_PATH))
    now = datetime.now(TZ)
    created_conversations = 0
    turns = 0
    feedback_up = feedback_down = 0
    for days_ago, conversations in SCHEDULE:
        day = now - timedelta(days=days_ago)
        minute_cursor = 0
        for conversation_index, conversation in enumerate(conversations):
            first_timestamp = None
            last_timestamp = None
            cid = None
            for turn_index, (question, rating) in enumerate(conversation):
                # 09:10 + one minute per turn, with a small offset per day/conversation.
                minute_cursor += 1
                stamp = day.replace(hour=9, minute=10, second=0, microsecond=0) + timedelta(
                    minutes=minute_cursor + conversation_index * 7 + days_ago * 0
                )
                if days_ago == 0 and stamp > now:
                    stamp = now - timedelta(minutes=len(conversation) - turn_index + 3)
                result = runtime.ask(question, conversation_id=cid)
                cid = result["conversation_id"]
                message_id = result["message_id"]
                stamp_iso = stamp.isoformat(timespec="seconds")
                con = runtime.db._connect()
                try:
                    con.execute(
                        "UPDATE messages SET created_at=? WHERE id IN (?,?)",
                        (stamp_iso, message_id - 1, message_id),
                    )
                    if first_timestamp is None:
                        first_timestamp = stamp_iso
                        con.execute("UPDATE conversations SET created_at=? WHERE id=?", (stamp_iso, cid))
                    last_timestamp = stamp_iso
                    con.commit()
                finally:
                    con.close()
                if rating is not None:
                    runtime.db.set_feedback(message_id, rating)
                    feedback_up += int(rating == 1)
                    feedback_down += int(rating == -1)
                turns += 1
            if cid and last_timestamp:
                con = runtime.db._connect()
                try:
                    con.execute("UPDATE conversations SET updated_at=? WHERE id=?", (last_timestamp, cid))
                    con.commit()
                finally:
                    con.close()
                created_conversations += 1
    overview = runtime.overview()
    print(f"Seeded {turns} turns in {created_conversations} conversations.")
    print(f"Feedback: +1={feedback_up}, -1={feedback_down}")
    print("Usage:", overview["usage"])
    print("Intent distribution:", overview["intent_distribution"])
    print("Database:", DB_PATH)


if __name__ == "__main__":
    main()
