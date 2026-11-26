"""Train the URL phishing classifier on lexical features (app.ml.features.url_features).

Data: SYNTHETIC URLs (datasets/synthetic/urls.csv). If the UCI PhiUSIIL Phishing URL dataset
(CC BY 4.0) is present at datasets/raw/PhiUSIIL_Phishing_URL_Dataset.csv it is added
(columns URL,label; in that dataset label 1 = legitimate, 0 = phishing - verify on download).

Evaluation is grouped by generator family so held-out URL patterns are unseen in training.
Run: uv run --project backend python -m ml.train_url
"""
from __future__ import annotations

import argparse
import csv

import numpy as np

from ml.common import DATASETS, SEED, binary_metrics, file_sha256, pick_threshold, reliability, save

VERSION_PREFIX = "1.0.0"


def load(include_uci: bool, limit_uci: int = 60000):
    path = DATASETS / "synthetic" / "urls.csv"
    if not path.exists():
        raise SystemExit("datasets/synthetic/urls.csv missing - run datasets/synthetic/generate.py first")
    urls, labels, groups = [], [], []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            urls.append(row["url"])
            labels.append(int(row["label"]))
            groups.append(row["family"])
    manifest = [{"name": "ScamShield synthetic URLs", "path": str(path.relative_to(DATASETS.parent)),
                 "rows": len(urls), "sha256": file_sha256(path), "license": "generated (project)", "synthetic": True}]
    uci = DATASETS / "raw" / "PhiUSIIL_Phishing_URL_Dataset.csv"
    if include_uci and uci.exists():
        n0 = len(urls)
        with uci.open(encoding="utf-8", errors="replace") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                if i >= limit_uci:
                    break
                urls.append(row["URL"])
                labels.append(0 if row["label"].strip() == "1" else 1)
                groups.append(f"uci_{i % 50}")
        manifest.append({"name": "UCI PhiUSIIL Phishing URL", "path": str(uci.relative_to(DATASETS.parent)),
                         "rows": len(urls) - n0, "sha256": file_sha256(uci), "license": "CC BY 4.0",
                         "synthetic": False})
    return urls, np.array(labels), groups, manifest


def build(kind: str):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    if kind == "rf":
        return RandomForestClassifier(n_estimators=200, min_samples_leaf=2, class_weight="balanced",
                                      random_state=SEED, n_jobs=-1)
    return Pipeline([("scale", StandardScaler()),
                     ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=SEED))])


def main() -> None:
    from sklearn.metrics import f1_score
    from sklearn.model_selection import GroupKFold, GroupShuffleSplit

    from app.ml.features import URL_FEATURE_NAMES, url_features

    ap = argparse.ArgumentParser()
    ap.add_argument("--no-uci", action="store_true")
    args = ap.parse_args()
    urls, y, groups, manifest = load(not args.no_uci)
    X = np.array([url_features(u) for u in urls], dtype=float)
    g = np.array(groups)
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=SEED).split(X, y, g))
    if len(set(y[te])) < 2:
        raise SystemExit("test split lacks a class; change seed")
    cv_scores = {}
    for kind in ("rf", "logreg"):
        scores = []
        for ftr, fva in GroupKFold(n_splits=4).split(X[tr], y[tr], g[tr]):
            if len(set(y[tr][fva])) < 2:
                continue
            m = build(kind).fit(X[tr][ftr], y[tr][ftr])
            scores.append(f1_score(y[tr][fva], m.predict(X[tr][fva])))
        cv_scores[kind] = round(float(np.mean(scores)), 4) if scores else 0.0
    best = max(cv_scores, key=cv_scores.get)
    oof = np.full(len(tr), np.nan)
    for ftr, fva in GroupKFold(n_splits=4).split(X[tr], y[tr], g[tr]):
        oof[fva] = build(best).fit(X[tr][ftr], y[tr][ftr]).predict_proba(X[tr][fva])[:, 1]
    threshold = pick_threshold(y[tr], oof, max_fpr=0.05)
    model = build(best).fit(X[tr], y[tr])
    proba = model.predict_proba(X[te])[:, 1]
    test = binary_metrics(y[te], proba, threshold)
    pred = (proba >= threshold).astype(int)
    importances = {}
    if best == "rf":
        importances = {n: round(float(v), 4) for n, v in sorted(
            zip(URL_FEATURE_NAMES, model.feature_importances_, strict=True), key=lambda t: -t[1])}
    final = build(best).fit(X, y)
    meta = {
        "task": "url", "name": "url-phishing-classifier", "version": f"{VERSION_PREFIX}+{manifest[0]['sha256'][:8]}",
        "algorithm": "RandomForest(lexical features)" if best == "rf" else "LogisticRegression(lexical features)",
        "features": URL_FEATURE_NAMES, "synthetic_data": all(m["synthetic"] for m in manifest),
        "dataset_manifest": manifest,
        "split": {"method": "GroupShuffleSplit by generator family", "test_size": 0.3, "seed": SEED,
                  "train_rows": int(len(tr)), "test_rows": int(len(te)), "test_groups": sorted(set(g[te]))},
        "model_selection": {"cv": "GroupKFold(4) on train, metric F1", "scores": cv_scores, "selected": best},
        "threshold": threshold,
        "threshold_policy": "lowest threshold with FPR <= 5% on grouped out-of-fold train predictions (min 0.5)",
        "metrics": {"test": test, "reliability": reliability(y[te], proba)},
        "feature_importance": importances,
        "errors": {"false_positives": [urls[i] for i in te[(pred == 1) & (y[te] == 0)][:8]],
                   "false_negatives": [urls[i] for i in te[(pred == 0) & (y[te] == 1)][:8]]},
        "intended_use": "One weighted indicator for non-official domains (weight capped). Never a standalone verdict.",
        "warning": "Metrics are measured on SYNTHETIC URLs and do NOT represent real-world performance.",
    }
    save("url", final, meta)
    print(f"url model: {meta['algorithm']} | CV={cv_scores} | test F1={test['f1']} AUC={test['roc_auc']}")


if __name__ == "__main__":
    main()