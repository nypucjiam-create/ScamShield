"""Train the message scam classifier (TF-IDF word+char -> linear model, calibrated).

Data: SYNTHETIC KK/RU/EN corpus (datasets/synthetic/messages.csv). If the UCI SMS Spam Collection
(CC BY 4.0) has been downloaded to datasets/raw/SMSSpamCollection it is added as English data
(spam ~ scam proxy - a documented approximation).

Evaluation is GROUPED BY TEMPLATE: test templates never appear in training, which avoids the
inflated scores a random split would give on template-generated data.

Run: uv run --project backend python -m ml.train_message
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from ml.common import DATASETS, SEED, binary_metrics, file_sha256, pick_threshold, reliability, save

VERSION_PREFIX = "1.0.0"


def load(include_uci: bool) -> tuple[list[str], np.ndarray, list[str], list[str], list[dict]]:
    path = DATASETS / "synthetic" / "messages.csv"
    if not path.exists():
        raise SystemExit("datasets/synthetic/messages.csv missing - run datasets/synthetic/generate.py first")
    texts, labels, groups, langs = [], [], [], []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            texts.append(row["text"])
            labels.append(int(row["label"]))
            groups.append(row["template_id"])
            langs.append(row["lang"])
    manifest = [{"name": "ScamShield synthetic messages", "path": str(path.relative_to(DATASETS.parent)),
                 "rows": len(texts), "sha256": file_sha256(path), "license": "generated (project)", "synthetic": True}]
    uci = DATASETS / "raw" / "SMSSpamCollection"
    if include_uci and uci.exists():
        n0 = len(texts)
        for i, line in enumerate(uci.read_text(encoding="utf-8", errors="replace").splitlines()):
            if "\t" not in line:
                continue
            lab, txt = line.split("\t", 1)
            texts.append(txt)
            labels.append(1 if lab.strip() == "spam" else 0)
            groups.append(f"uci_{i % 50}")
            langs.append("en")
        manifest.append({"name": "UCI SMS Spam Collection", "path": str(uci.relative_to(DATASETS.parent)),
                         "rows": len(texts) - n0, "sha256": file_sha256(uci), "license": "CC BY 4.0",
                         "synthetic": False, "note": "spam used as a proxy label for scam"})
    return texts, np.array(labels), groups, langs, manifest


def build(kind: str):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, Pipeline
    from sklearn.svm import LinearSVC

    feats = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, max_features=40000)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True,
                                 max_features=80000)),
    ])
    if kind == "logreg":
        clf = LogisticRegression(C=4.0, max_iter=2000, class_weight="balanced", random_state=SEED)
    else:
        clf = CalibratedClassifierCV(LinearSVC(C=0.5, class_weight="balanced", random_state=SEED), cv=3)
    return Pipeline([("features", feats), ("clf", clf)])


def main() -> None:
    from sklearn.model_selection import GroupKFold, GroupShuffleSplit

    from app.ml.features import normalize_text

    ap = argparse.ArgumentParser()
    ap.add_argument("--no-uci", action="store_true")
    args = ap.parse_args()
    raw, y, groups, langs, manifest = load(not args.no_uci)
    X = np.array([normalize_text(t) for t in raw], dtype=object)
    g = np.array(groups)

    split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEED)
    tr, te = next(split.split(X, y, g))
    # ensure both classes in test
    assert len(set(y[te])) == 2, "test split lacks a class; change seed"

    cv_scores: dict[str, float] = {}
    gkf = GroupKFold(n_splits=5)
    from sklearn.metrics import f1_score

    for kind in ("logreg", "linsvc"):
        scores = []
        for ftr, fva in gkf.split(X[tr], y[tr], g[tr]):
            m = build(kind).fit(X[tr][ftr], y[tr][ftr])
            scores.append(f1_score(y[tr][fva], m.predict(X[tr][fva])))
        cv_scores[kind] = round(float(np.mean(scores)), 4)
    best = max(cv_scores, key=cv_scores.get)
    oof = np.zeros(len(tr))
    for ftr, fva in gkf.split(X[tr], y[tr], g[tr]):
        oof[fva] = build(best).fit(X[tr][ftr], y[tr][ftr]).predict_proba(X[tr][fva])[:, 1]
    threshold = pick_threshold(y[tr], oof, max_fpr=0.05)
    model = build(best).fit(X[tr], y[tr])
    proba = model.predict_proba(X[te])[:, 1]
    test = binary_metrics(y[te], proba, threshold)
    test_at_05 = binary_metrics(y[te], proba, 0.5)
    per_lang = {}
    langs_arr = np.array(langs)
    for lang in sorted(set(langs)):
        mask = langs_arr[te] == lang
        if mask.sum() >= 50 and len(set(y[te][mask])) == 2:
            per_lang[lang] = binary_metrics(y[te][mask], proba[mask], threshold)
    pred = (proba >= threshold).astype(int)
    errors = {
        "false_positives": [raw[i][:160] for i in te[(pred == 1) & (y[te] == 0)][:8]],
        "false_negatives": [raw[i][:160] for i in te[(pred == 0) & (y[te] == 1)][:8]],
    }
    final = build(best).fit(X, y)  # refit on all data for serving; reported metrics come from held-out test
    data_sha = manifest[0]["sha256"][:8]
    meta = {
        "task": "message", "name": "message-scam-classifier", "version": f"{VERSION_PREFIX}+{data_sha}",
        "algorithm": "tfidf(word1-2 + char_wb3-5) + " + ("LogisticRegression" if best == "logreg" else
                                                          "LinearSVC(calibrated)"),
        "synthetic_data": all(m["synthetic"] for m in manifest), "dataset_manifest": manifest,
        "split": {"method": "GroupShuffleSplit by template_id", "test_size": 0.25, "seed": SEED,
                  "train_rows": int(len(tr)), "test_rows": int(len(te)), "test_groups": sorted(set(g[te]))},
        "model_selection": {"cv": "GroupKFold(5) on train, metric F1", "scores": cv_scores, "selected": best},
        "threshold": threshold,
        "threshold_policy": "lowest threshold with FPR <= 5% on grouped out-of-fold train predictions (min 0.5)",
        "metrics": {"test": test, "test_at_0.5": test_at_05, "per_language": per_lang, "reliability": reliability(y[te], proba)},
        "errors": errors,
        "intended_use": "One weighted indicator inside the ScamShield risk engine (weight capped). Never a "
                        "standalone verdict.",
        "warning": "Metrics are measured on SYNTHETIC template data and do NOT represent real-world performance.",
    }
    save("message", final, meta)
    print(f"message model: {meta['algorithm']} | CV={cv_scores} | test F1={test['f1']} AUC={test['roc_auc']}")


if __name__ == "__main__":
    main()