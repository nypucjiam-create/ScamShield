"""Render ml/model_card.md from backend/app/ml/artifacts/*_metrics.json. Run: python -m ml.make_model_card"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "backend" / "app" / "ml" / "artifacts"


def _row(t: dict) -> str:
    return (f"| {t['threshold']} | {t['accuracy']} | {t['precision']} | {t['recall']} | {t['f1']} | "
            f"{t['roc_auc']} | {t['false_positive_rate']} |")


def main() -> None:
    m = json.loads((ART / "message_metrics.json").read_text(encoding="utf-8"))
    u = json.loads((ART / "url_metrics.json").read_text(encoding="utf-8"))
    mt, ut = m["metrics"]["test"], u["metrics"]["test"]
    head = "| Threshold | Accuracy | Precision | Recall | F1 | ROC-AUC | FPR |\n|---|---|---|---|---|---|---|"
    langs = "\n".join(f"| {k} | {v['n']} | {v['precision']} | {v['recall']} | {v['f1']} | {v['false_positive_rate']} |"
                      for k, v in m["metrics"]["per_language"].items())
    doc = f"""# Model Card — ScamShield KZ classifiers

> **SYNTHETIC DATA WARNING.** Both models were trained and evaluated **only on synthetic,
> template-generated data** (`datasets/synthetic/generate.py`, seed 42). Metrics describe
> generalisation to *unseen templates / URL families* inside that synthetic distribution and
> **do not represent real-world performance**. No real user data was used. Retrain on licensed
> real data (see `datasets/README.md`) before relying on these numbers.

Regenerate: `uv run --project backend python -m ml.train_message`, `... -m ml.train_url`,
`python -m ml.make_model_card`, then `uv run --project backend python -m app.cli register-models` (from `backend/`).

## Intended use
- One **weighted indicator** (`ml_text_scam`, `ml_url_phishing`) inside the deterministic risk engine.
- Indicator strength is scaled from the operating threshold to 1.0 and the ML weight is capped (≤ 0.6):
  the model alone can never produce a *Critical* result.
- Not a standalone verdict; never used to claim content is "safe".

## 1. Message scam classifier — `{m['version']}`
- Algorithm: {m['algorithm']}
- Model selection: {m['model_selection']['cv']} → {m['model_selection']['scores']}, selected `{m['model_selection']['selected']}`
- Split: {m['split']['method']}; train {m['split']['train_rows']} / test {m['split']['test_rows']} rows
- Operating threshold: **{m['threshold']}** — {m['threshold_policy']}

{head}
{_row(mt)}
{_row(m['metrics']['test_at_0.5'])}

Per language (held-out test, at operating threshold):

| Lang | n | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
{langs}

Confusion matrix (test, operating threshold): {mt['confusion_matrix']}

## 2. URL phishing classifier — `{u['version']}`
- Algorithm: {u['algorithm']} over {len(u['features'])} lexical features
- Model selection: {u['model_selection']['cv']} → {u['model_selection']['scores']}, selected `{u['model_selection']['selected']}`
- Split: {u['split']['method']}; train {u['split']['train_rows']} / test {u['split']['test_rows']} rows
- Operating threshold: **{u['threshold']}** — {u['threshold_policy']}

{head}
{_row(ut)}

Confusion matrix (test): {ut['confusion_matrix']}

## Limitations and risks
- Synthetic templates cannot capture real fraud creativity; expect different (likely lower) performance on real data.
- The message model generalises only moderately to unseen templates (see FPR above) — this is why the
  rule engine carries most of the weight and ML is capped.
- Kazakh-language templates were written without native-speaker review — **requires review**.
- Lexical URL features are evadable; DNS/TLS/brand-registry checks complement them.
- Calibration (`reliability` in metrics.json) is measured on synthetic data only.
- Artifact integrity: the backend refuses to load a model whose SHA-256 differs from its metrics file.

## Ethics and privacy
- Training data contains no personal data. Predictions are computed in memory; only redacted excerpts are persisted.
- False-positive harm (legitimate businesses flagged) is mitigated by official-domain mitigation and wording
  that never asserts fraud as fact.
"""
    (ROOT / "ml" / "model_card.md").write_text(doc, encoding="utf-8", newline="\n")
    print("ml/model_card.md written")


if __name__ == "__main__":
    main()
