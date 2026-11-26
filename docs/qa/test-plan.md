# Test plan

## Levels
| Level | Tool | Location | Run |
|---|---|---|---|
| Unit | pytest | `backend/tests/test_scanner_units.py`, `test_safenet.py` | `uv run pytest -q` |
| Integration (real Postgres, ASGI client) | pytest + httpx | `backend/tests/test_*.py` | same |
| ML contract | pytest | `backend/tests/test_ml.py` | same |
| AI guardrails eval | Python | `evals/run_evals.py` | `uv run --project backend python evals/run_evals.py` |
| End-to-end + accessibility | Playwright + axe | `frontend/e2e/` | `npx playwright test` |
| Performance | k6 | `tests/k6/` | see README |
| Security | Gitleaks, Trivy, pip-audit, npm audit | `.github/workflows/security.yml` | CI |

## Entry / exit criteria
- **Entry:** feature merged behind passing lint and typecheck.
- **Exit:** all tests pass; no serious/critical axe violations on key pages; k6 thresholds met; no high/critical audit findings without an accepted exception.

## Risk-based priorities
1. Access control and tenant isolation.
2. SSRF and passive scanning boundaries.
3. Payment webhook integrity and quota enforcement.
4. Redaction and admin privacy.
5. Scoring correctness on known scam patterns.

## Defect management
Severity S1–S4; false positives use `.github/ISSUE_TEMPLATE/false_positive.md`.

User acceptance testing: see [uat-template.md](uat-template.md). Results: [mvp-verification.md](mvp-verification.md).
