"""Shared training utilities: paths, reproducibility, metrics, artifact writing, model card."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

ARTIFACTS = BACKEND / "app" / "ml" / "artifacts"
REPORTS = ROOT / "ml" / "reports"
DATASETS = ROOT / "datasets"
SEED = 42


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def binary_metrics(y_true: np.ndarray, proba: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    from sklearn.metrics import (
        accuracy_score,
        brier_score_loss,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    pred = (proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    out: dict[str, Any] = {
        "n": int(len(y_true)), "positives": int(y_true.sum()), "threshold": threshold,
        "accuracy": round(float(accuracy_score(y_true, pred)), 4),
        "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
        "brier": round(float(brier_score_loss(y_true, proba)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "false_positive_rate": round(float(fp / (fp + tn)) if (fp + tn) else 0.0, 4),
    }
    try:
        out["roc_auc"] = round(float(roc_auc_score(y_true, proba)), 4)
    except ValueError:
        out["roc_auc"] = None
    return out


def reliability(y_true: np.ndarray, proba: np.ndarray, bins: int = 10) -> list[dict[str, Any]]:
    edges = np.linspace(0, 1, bins + 1)
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        mask = (proba >= lo) & (proba < hi if hi < 1 else proba <= hi)
        if mask.sum() == 0:
            continue
        rows.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": int(mask.sum()), "mean_predicted": round(float(proba[mask].mean()), 3),
                     "observed_rate": round(float(y_true[mask].mean()), 3)})
    return rows


def environment() -> dict[str, str]:
    import sklearn

    return {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__,
            "platform": platform.platform()}


def save(task: str, model: Any, meta: dict[str, Any]) -> Path:
    import joblib

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    model_path = ARTIFACTS / f"{task}_model.joblib"
    joblib.dump(model, model_path, compress=3)
    meta["artifact_sha256"] = file_sha256(model_path)
    meta["trained_at"] = datetime.now(UTC).isoformat()
    meta["environment"] = environment()
    (ARTIFACTS / f"{task}_metrics.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS / f"{task}_metrics.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return model_path

def pick_threshold(y_true: np.ndarray, proba: np.ndarray, max_fpr: float = 0.05) -> float:
    """Lowest threshold (max recall) whose false-positive rate on out-of-fold predictions is <= max_fpr."""
    neg = proba[y_true == 0]
    if len(neg) == 0:
        return 0.5
    best = 0.99
    for t in np.round(np.arange(0.30, 0.991, 0.01), 2):
        if float((neg >= t).mean()) <= max_fpr:
            best = float(t)
            break
    return max(0.5, best)
