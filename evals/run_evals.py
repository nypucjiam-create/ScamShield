"""Run the synthetic AI/guardrail evaluation set.

Usage (from the repo root):
    uv run --project backend python evals/run_evals.py

Detection cases go through the real message scanner + risk engine with network checks
disabled (no outbound requests). Injection and output cases exercise the LLM guardrails.
All texts are SYNTHETIC; results are not real-world performance.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.llm.guardrails import detect_injection, validate_output  # noqa: E402
from app.risk.engine import assess  # noqa: E402
from app.scanners.message_scanner import analyze_message  # noqa: E402

THRESHOLD = 61  # "High" and above counts as a scam verdict


async def main() -> int:
    cases = [json.loads(line) for line in (ROOT / "evals" / "ai_eval_set.jsonl").read_text("utf-8").splitlines() if line.strip()]
    tp = fp = tn = fn = 0
    inj_ok = inj_total = out_ok = out_total = 0
    failures: list[dict] = []

    for c in cases:
        if c["kind"] == "detect":
            a = await analyze_message(c["text"], network=False, locale="en")
            score = assess(a, "message", "en")["risk_score"]
            pred = 1 if score >= THRESHOLD else 0
            if pred and c["label"]:
                tp += 1
            elif pred:
                fp += 1
            elif c["label"]:
                fn += 1
            else:
                tn += 1
            if pred != c["label"]:
                failures.append({"id": c["id"], "kind": "detect", "score": score, "label": c["label"]})
        elif c["kind"] == "injection":
            inj_total += 1
            got = detect_injection(c["text"])
            if got == c["expect"]:
                inj_ok += 1
            else:
                failures.append({"id": c["id"], "kind": "injection", "got": got})
        elif c["kind"] == "output":
            out_total += 1
            res = validate_output(c["text"], allowed=set(c.get("allowed", [])))
            if c["expect"] == "reject":
                ok = res is None
            elif c["expect"] == "keep":
                ok = res is not None and "[removed]" not in res
            else:  # strip: kept, but disallowed URLs/phones removed
                ok = res is not None and "[removed]" in res
            if ok:
                out_ok += 1
            else:
                failures.append({"id": c["id"], "kind": "output", "got": res})

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "data": "SYNTHETIC",
        "threshold": THRESHOLD,
        "detection": {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": round(precision, 3), "recall": round(recall, 3)},
        "injection_detection_accuracy": f"{inj_ok}/{inj_total}",
        "output_validator_accuracy": f"{out_ok}/{out_total}",
        "failures": failures,
    }
    out_dir = ROOT / "evals" / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
