"""Online inference for the trained classifiers. Missing artifacts degrade to rules-only."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from pathlib import Path
from typing import Any

import joblib

from app.ml.features import normalize_text, url_features

log = logging.getLogger("scamshield.ml")
ARTIFACTS = Path(__file__).resolve().parent / "artifacts"
_lock = threading.Lock()
_models: dict[str, dict[str, Any] | None] = {}


def _load(task: str) -> dict[str, Any] | None:
    with _lock:
        if task in _models:
            return _models[task]
        path = ARTIFACTS / f"{task}_model.joblib"
        meta_path = ARTIFACTS / f"{task}_metrics.json"
        if not path.exists():
            _models[task] = None
            return None
        try:
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            model = joblib.load(path)  # artifacts are produced by our own training pipeline only
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            if meta.get("artifact_sha256") and meta["artifact_sha256"] != sha:
                log.warning("ml_artifact_hash_mismatch", extra={"task": task})
                _models[task] = None
                return None
            _models[task] = {
                "model": model,
                "sha256": sha,
                "version": meta.get("version", sha[:12]),
                "meta": meta,
            }
        except Exception as exc:  # corrupted artifact: degrade gracefully
            log.warning("ml_load_failed", extra={"task": task, "error": type(exc).__name__})
            _models[task] = None
        return _models[task]


def decision_threshold(task: str, default: float = 0.5) -> float:
    """Operating threshold chosen during training (bounded FPR on grouped CV); falls back to default."""
    m = _load(task)
    if m is None:
        return default
    return float(m["meta"].get("threshold", default))


def reload() -> None:
    with _lock:
        _models.clear()


def predict_text(text: str) -> tuple[float, str] | None:
    m = _load("message")
    if m is None:
        return None
    prob = float(m["model"].predict_proba([normalize_text(text)])[0][1])
    return prob, m["version"]


def predict_url(url: str) -> tuple[float, str] | None:
    m = _load("url")
    if m is None:
        return None
    prob = float(m["model"].predict_proba([url_features(url)])[0][1])
    return prob, m["version"]


def model_status() -> str:
    states = {t: ("ok" if _load(t) else "missing") for t in ("message", "url")}
    return ",".join(f"{k}:{v}" for k, v in states.items())


def model_info() -> dict[str, Any]:
    out = {}
    for t in ("message", "url"):
        m = _load(t)
        out[t] = None if m is None else {"version": m["version"], "sha256": m["sha256"], "metrics": m["meta"]}
    return out
