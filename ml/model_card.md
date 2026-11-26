# Model Card — ScamShield KZ classifiers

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

## 1. Message scam classifier — `1.0.0+57f280c8`
- Algorithm: tfidf(word1-2 + char_wb3-5) + LinearSVC(calibrated)
- Model selection: GroupKFold(5) on train, metric F1 → {'logreg': 0.7064, 'linsvc': 0.7067}, selected `linsvc`
- Split: GroupShuffleSplit by template_id; train 3665 / test 1135 rows
- Operating threshold: **0.88** — lowest threshold with FPR <= 5% on grouped out-of-fold train predictions (min 0.5)

| Threshold | Accuracy | Precision | Recall | F1 | ROC-AUC | FPR |
|---|---|---|---|---|---|---|
| 0.88 | 0.7436 | 0.6831 | 0.6905 | 0.6868 | 0.863 | 0.2199 |
| 0.5 | 0.585 | 0.4945 | 0.8831 | 0.634 | 0.863 | 0.6196 |

Per language (held-out test, at operating threshold):

| Lang | n | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
| en | 251 | 0.0 | 0.0 | 0.0 | 0.1512 |
| kk | 355 | 1.0 | 0.452 | 0.6226 | 0.0 |
| ru | 529 | 0.6713 | 1.0 | 0.8034 | 0.4034 |

Confusion matrix (test, operating threshold): {'tn': 525, 'fp': 148, 'fn': 143, 'tp': 319}

## 2. URL phishing classifier — `1.0.0+497688ca`
- Algorithm: LogisticRegression(lexical features) over 21 lexical features
- Model selection: GroupKFold(4) on train, metric F1 → {'rf': 0.8327, 'logreg': 0.8972}, selected `logreg`
- Split: GroupShuffleSplit by generator family; train 3836 / test 964 rows
- Operating threshold: **0.5** — lowest threshold with FPR <= 5% on grouped out-of-fold train predictions (min 0.5)

| Threshold | Accuracy | Precision | Recall | F1 | ROC-AUC | FPR |
|---|---|---|---|---|---|---|
| 0.5 | 0.9471 | 1.0 | 0.7151 | 0.8339 | 0.9964 | 0.0 |

Confusion matrix (test): {'tn': 785, 'fp': 0, 'fn': 51, 'tp': 128}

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
