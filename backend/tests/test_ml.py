import json

import pytest

from app.ml import inference


def test_models_load_and_predict_in_range():
    if inference.model_info()["message"] is None:
        pytest.skip("models not trained")
    p, version = inference.predict_text("Сообщите код из SMS, чтобы отменить перевод")
    assert 0.0 <= p <= 1.0 and version
    q, _ = inference.predict_url("http://kaspi-bonus.top/login")
    assert 0.0 <= q <= 1.0
    assert 0.5 <= inference.decision_threshold("message") < 1.0


def test_metrics_labelled_synthetic():
    for task in ("message", "url"):
        path = inference.ARTIFACTS / f"{task}_metrics.json"
        if not path.exists():
            pytest.skip("models not trained")
        meta = json.loads(path.read_text(encoding="utf-8"))
        assert meta["synthetic_data"] is True
        assert "SYNTHETIC" in meta["warning"]
        for k in ("accuracy", "precision", "recall", "f1", "roc_auc", "confusion_matrix"):
            assert k in meta["metrics"]["test"]


def test_hash_mismatch_degrades(tmp_path, monkeypatch):
    src = inference.ARTIFACTS / "url_model.joblib"
    if not src.exists():
        pytest.skip("models not trained")
    (tmp_path / "url_model.joblib").write_bytes(src.read_bytes())
    (tmp_path / "url_metrics.json").write_text(json.dumps({"artifact_sha256": "0" * 64}), encoding="utf-8")
    monkeypatch.setattr(inference, "ARTIFACTS", tmp_path)
    inference.reload()
    try:
        assert inference.predict_url("https://example.com") is None
    finally:
        monkeypatch.undo()
        inference.reload()


def test_missing_model_falls_back_to_rules(tmp_path, monkeypatch):
    from app.risk.engine import Analysis
    from app.scanners.message_scanner import ml_text

    monkeypatch.setattr(inference, "ARTIFACTS", tmp_path)
    inference.reload()
    try:
        a = Analysis()
        ml_text("hello", a)
        assert "ml_unavailable" in a.limitations
    finally:
        monkeypatch.undo()
        inference.reload()
