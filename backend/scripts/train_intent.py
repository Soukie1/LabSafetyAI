from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from app.intent import LABEL_INFO, build_pipeline, load_intent_dataset, train_final_model

RESULTS_DIR = ROOT / "experiments" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    rows = load_intent_dataset()
    texts = [row["text"] for row in rows]
    y = np.array([row["label"] for row in rows])
    labels = list(LABEL_INFO.keys())
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    models = ["char_lr", "char_svc", "char_svc_cal", "char_nb", "word_lr"]
    display_names = {
        "char_lr": "字符 1–4gram TF-IDF + Logistic Regression",
        "char_svc": "字符 1–4gram TF-IDF + LinearSVC",
        "char_svc_cal": "字符 1–4gram TF-IDF + 校准 LinearSVC（最终模型）",
        "char_nb": "字符 1–4gram TF-IDF + ComplementNB",
        "word_lr": "领域分词 TF-IDF + Logistic Regression",
    }
    results = {"dataset_size": len(rows), "n_classes": len(labels), "n_splits": 5, "models": {}}
    predictions: dict[str, np.ndarray] = {}
    for kind in models:
        started = time.perf_counter()
        pred = cross_val_predict(build_pipeline(kind), texts, y, cv=cv, method="predict", n_jobs=1)
        elapsed = time.perf_counter() - started
        macro = precision_recall_fscore_support(y, pred, average="macro", zero_division=0)
        weighted = precision_recall_fscore_support(y, pred, average="weighted", zero_division=0)
        results["models"][kind] = {
            "display_name": display_names[kind],
            "accuracy": round(float(accuracy_score(y, pred)), 4),
            "macro_precision": round(float(macro[0]), 4),
            "macro_recall": round(float(macro[1]), 4),
            "macro_f1": round(float(macro[2]), 4),
            "weighted_f1": round(float(weighted[2]), 4),
            "support": int(len(y)),
            "cv_seconds": round(elapsed, 3),
        }
        predictions[kind] = pred
        print(kind, results["models"][kind])
    best_pred = predictions["char_svc_cal"]
    per_class = precision_recall_fscore_support(y, best_pred, labels=labels, zero_division=0)
    per_class_rows = []
    for i, label in enumerate(labels):
        per_class_rows.append(
            {
                "label": label,
                "name": LABEL_INFO[label]["name"],
                "precision": round(float(per_class[0][i]), 4),
                "recall": round(float(per_class[1][i]), 4),
                "f1": round(float(per_class[2][i]), 4),
                "support": int(per_class[3][i]),
            }
        )
    cm = confusion_matrix(y, best_pred, labels=labels).tolist()
    results["best_model"] = "char_svc_cal"
    results["per_class"] = per_class_rows
    results["labels"] = labels
    results["confusion_matrix"] = cm
    (RESULTS_DIR / "intent_metrics.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = ["意图识别模型 5 折分层交叉验证结果", "=" * 72, f"样本数: {len(rows)}，类别数: {len(labels)}"]
    for kind in models:
        m = results["models"][kind]
        lines.append(
            f"{m['display_name']}: Acc={m['accuracy']:.4f} Macro-F1={m['macro_f1']:.4f} "
            f"Weighted-F1={m['weighted_f1']:.4f} time={m['cv_seconds']:.2f}s"
        )
    lines.append("\n最终模型 char_svc_cal 各类别指标（out-of-fold predictions）")
    for row in per_class_rows:
        lines.append(
            f"{row['label']:<12} {row['name']:<14} P={row['precision']:.4f} R={row['recall']:.4f} "
            f"F1={row['f1']:.4f} n={row['support']}"
        )
    (RESULTS_DIR / "intent_report.txt").write_text("\n".join(lines), encoding="utf-8")
    train_final_model(kind="char_svc_cal")
    print("Saved final model:", ROOT / "backend" / "artifacts" / "intent_model.joblib")


if __name__ == "__main__":
    main()
