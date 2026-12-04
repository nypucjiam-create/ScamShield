"""Weekly status report draft (ЛЗ 13): the script counts, the model only writes prose.

Usage (from the repo root):
    uv run --project backend python scripts/status_report.py            # numbers only
    uv run --project backend python scripts/status_report.py --llm      # + LLM draft

Inputs are project files only: docs/requirements/backlog.csv, evals/results/latest.json and
`git log`. No personal data, credentials or user scans are read or sent. With --llm the
aggregated numbers and task titles are sent to the provider configured in backend/.env
(LLM_PROVIDER=gemini, LLM_API_KEY); the key is never printed.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SYSTEM = (
    "Ты помогаешь руководителю проекта ScamShield KZ. Напиши черновик еженедельного статус-отчёта "
    "на русском языке, не больше 180 слов, разделы: «Сделано», «Дальше», «Риски», «Нужно решение». "
    "Используй ТОЛЬКО числа и задачи из блока ДАННЫЕ, ничего не добавляй и не округляй. "
    "Если данных для раздела нет, напиши «нет данных»."
)


def points(rows: list[dict]) -> int:
    return sum(int(r["Estimate (points)"] or 0) for r in rows)


def collect() -> dict:
    with (ROOT / "docs/requirements/backlog.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    mvp = [r for r in rows if r["Milestone"] != "Post-MVP"]
    done_mvp = [r for r in mvp if r["Status"] == "Done"]
    evals = json.loads((ROOT / "evals/results/latest.json").read_text("utf-8"))
    commits = subprocess.run(  # noqa: S603 - fixed argv, no user input
        ["git", "-C", str(ROOT), "rev-list", "--count", "HEAD"],  # noqa: S607
        capture_output=True,
        text=True,
    ).stdout.strip()
    return {
        "date": date.today().isoformat(),
        "tasks_total": len(rows),
        "tasks_by_status": dict(Counter(r["Status"] for r in rows)),
        "mvp_points_done": points(done_mvp),
        "mvp_points_total": points(mvp),
        "mvp_percent_done": round(100 * points(done_mvp) / points(mvp), 1),
        "in_progress": [r["Title"] for r in rows if r["Status"] == "In progress"],
        "todo_mvp": [r["Title"] for r in mvp if r["Status"] == "To do"],
        "todo_post_mvp_must": [
            r["Title"] for r in rows if r["Milestone"] == "Post-MVP" and r["Priority"] == "Must"
        ],
        "evals": {
            "data": evals["data"],
            "detection": evals["detection"],
            "injection": evals["injection_detection_accuracy"],
            "output_validator": evals["output_validator_accuracy"],
            "generated_at": evals["generated_at"],
        },
        "git_commits": commits,
    }


def draft_with_llm(data: dict) -> str | None:
    sys.path.insert(0, str(ROOT / "backend"))
    os.chdir(ROOT / "backend")  # settings read backend/.env
    from app.llm.providers import get_provider

    provider = get_provider()
    if provider is None:
        return None
    user = "ДАННЫЕ:\n" + json.dumps(data, ensure_ascii=False, indent=1)
    reply = asyncio.run(provider.complete(SYSTEM, user, max_tokens=600))
    return reply.text if reply else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="ask the configured LLM for a prose draft")
    args = ap.parse_args()
    data = collect()
    print(json.dumps(data, ensure_ascii=False, indent=2))
    if args.llm:
        text = draft_with_llm(data)
        print("\n--- LLM draft (check every number against the block above) ---")
        print(text or "LLM is not configured or returned nothing: write the text by hand.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
