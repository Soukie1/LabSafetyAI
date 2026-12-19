from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
ARTIFACT_DIR = BACKEND_DIR / "artifacts"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
DB_PATH = Path(os.environ.get("LABSAFETY_DB", str(ARTIFACT_DIR / "labsafety.db")))

CORPUS_FILE = DATA_DIR / "corpus.json"
GRAPH_FILE = DATA_DIR / "graph.json"
INTENT_DATASET_FILE = DATA_DIR / "intent_dataset.json"
INTENT_MODEL_FILE = ARTIFACT_DIR / "intent_model.joblib"
QUICK_QUESTIONS_FILE = DATA_DIR / "quick_questions.json"

APP_NAME = "LabSafetyAI · 实验室安全智能问答系统"
VERSION = "1.0.0"

ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)


def runtime_config() -> dict:
    """Read runtime options on demand so tests can override environment variables."""
    mode = os.environ.get("LABSAFETY_LLM_MODE", "offline").strip().lower()
    return {
        "llm_mode": mode if mode in {"offline", "openai_compatible"} else "offline",
        "llm_base_url": os.environ.get("LABSAFETY_LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/"),
        "llm_model": os.environ.get("LABSAFETY_LLM_MODEL", "deepseek-chat"),
        "llm_api_key": os.environ.get("LABSAFETY_LLM_API_KEY", ""),
        "llm_timeout": float(os.environ.get("LABSAFETY_LLM_TIMEOUT", "25")),
    }
