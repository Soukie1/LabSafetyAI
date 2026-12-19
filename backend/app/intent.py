from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from .config import INTENT_DATASET_FILE, INTENT_MODEL_FILE
from .retriever import tokenize

LABEL_INFO: dict[str, dict[str, str]] = {
    "hazard": {"name": "危害特性", "icon": "warning"},
    "ppe": {"name": "个体防护", "icon": "shield"},
    "storage": {"name": "储存与相容性", "icon": "box"},
    "emergency": {"name": "应急处置", "icon": "first-aid"},
    "waste": {"name": "废物处置", "icon": "recycle"},
    "equipment": {"name": "设备与操作", "icon": "tool"},
    "regulation": {"name": "通用规则", "icon": "document"},
    "out_of_scope": {"name": "超出范围", "icon": "block"},
}


def label_name(label: str) -> str:
    return LABEL_INFO.get(label, {}).get("name", label)


def load_intent_dataset(path: Path = INTENT_DATASET_FILE) -> list[dict[str, str]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [{"text": str(row["text"]).strip(), "label": str(row["label"])} for row in payload["samples"]]


def build_pipeline(kind: str = "char_lr", seed: int = 42) -> Pipeline:
    """Build one of the classifiers compared in the intent-recognition experiment."""
    if kind == "char_lr":
        return Pipeline(
            [
                ("features", TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 4), sublinear_tf=True)),
                (
                    "classifier",
                    LogisticRegression(
                        C=16.0, max_iter=3000, class_weight="balanced", random_state=seed, solver="liblinear"
                    ),
                ),
            ]
        )
    if kind == "char_svc":
        return Pipeline(
            [
                ("features", TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 4), sublinear_tf=True)),
                ("classifier", LinearSVC(C=4.0, class_weight="balanced", random_state=seed, max_iter=5000)),
            ]
        )
    if kind == "char_svc_cal":
        return Pipeline(
            [
                ("features", TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 4), sublinear_tf=True)),
                (
                    "classifier",
                    CalibratedClassifierCV(
                        LinearSVC(C=4.0, class_weight="balanced", random_state=seed, max_iter=5000),
                        method="sigmoid",
                        cv=4,
                    ),
                ),
            ]
        )
    if kind == "char_nb":
        return Pipeline(
            [
                ("features", TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 4), sublinear_tf=True)),
                ("classifier", ComplementNB(alpha=0.1)),
            ]
        )
    if kind == "word_lr":
        return Pipeline(
            [
                (
                    "features",
                    TfidfVectorizer(tokenizer=tokenize, token_pattern=None, lowercase=False, sublinear_tf=True),
                ),
                (
                    "classifier",
                    LogisticRegression(
                        C=10.0, max_iter=3000, class_weight="balanced", random_state=seed, solver="liblinear"
                    ),
                ),
            ]
        )
    raise ValueError(f"Unknown intent classifier kind: {kind}")


def train_final_model(path: Path = INTENT_MODEL_FILE, kind: str = "char_svc_cal") -> dict[str, Any]:
    rows = load_intent_dataset()
    texts = [row["text"] for row in rows]
    labels = [row["label"] for row in rows]
    model = build_pipeline(kind)
    model.fit(texts, labels)
    artifact = {
        "model": model,
        "kind": kind,
        "labels": list(LABEL_INFO.keys()),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_size": len(rows),
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, path, compress=3)
    return artifact


class IntentService:
    def __init__(self, model_path: Path = INTENT_MODEL_FILE, auto_train: bool = True):
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            if not auto_train:
                raise FileNotFoundError(self.model_path)
            train_final_model(self.model_path)
        self.artifact = joblib.load(self.model_path)
        self.model = self.artifact["model"]
        self.kind = self.artifact.get("kind", "unknown")
        self.classes = list(self.model.classes_)

    def predict(self, text: str) -> dict[str, Any]:
        prediction = str(self.model.predict([text])[0])
        if hasattr(self.model, "predict_proba"):
            probabilities = self.model.predict_proba([text])[0]
        else:
            # This branch is only relevant for non-default classifiers used in ablations.
            decision = self.model.decision_function([text])[0]
            exps = __import__("numpy").exp(decision - max(decision))
            probabilities = exps / exps.sum()
        pairs = sorted(zip(self.classes, [float(p) for p in probabilities]), key=lambda kv: -kv[1])
        confidence = next((p for label, p in pairs if label == prediction), pairs[0][1])
        return {
            "label": prediction,
            "name": label_name(prediction),
            "confidence": round(confidence, 4),
            "top": [
                {"label": label, "name": label_name(label), "confidence": round(prob, 4)}
                for label, prob in pairs[:3]
            ],
            "model": self.kind,
            "dataset_size": self.artifact.get("dataset_size"),
        }
