# MVP verification record

All results below come from commands run on the development machine (Windows 11, Docker Desktop, Python 3.13 via uv, Node 24) during milestone M5 and the closing pass on 2026-11-26. **Nothing here comes from GitHub Actions:** the repository has no remote yet, so CI has never run. The ML metrics are measured on **synthetic** data.

## 1. Backend tests and lint
```
cd backend
uv run pytest -q --cov=app
131 passed
TOTAL coverage: 82%
uv run ruff check app tests        → All checks passed
uv run ruff format --check app tests → 103 files already formatted
```
Coverage meets the 80% target overall. The least-covered modules are network-dependent paths: `scanners/intel.py` (19%, optional reputation APIs), `scanners/email_scanner.py` (57%), `scanners/url_scanner.py` (59%). They are exercised offline only.

The rate-limit test `test_api_key_scan_rate_limit_and_revoke` used to fail intermittently: the limiter uses clock-aligned 60-second windows, and a burst that straddled a minute boundary reset the counter. The test now pins the limiter clock. It passed in 3 of 3 repeated runs and in the full suite.

## 2. Migrations
Run against a scratch database (`scamshield_ci`, dropped afterwards): `alembic upgrade head → downgrade base → upgrade head` all succeeded, then `python -m app.cli seed` succeeded.

## 3. Frontend
```
npm run lint       → pass
npm run typecheck  → pass (next typegen && tsc --noEmit)
npm run build      → pass (standalone output)
```

## 4. End-to-end (Playwright 1.65.1, Chrome channel)
```
PW_CHANNEL=chrome npx playwright test
14 passed (1.1m)    # against local dev servers
14 passed (52.7s)   # against the full docker compose stack (section 7)
```
These are the criteria the tests cover:

| Criterion | Spec |
|---|---|
| Landing renders in kk / ru / en with the matching `lang` attribute; an unknown locale returns 404 | `frontend/e2e/public.spec.ts` |
| A guest who opens the app area is redirected to login | `public.spec.ts` |
| Pricing shows 2,990 ₸ and 19,990 ₸ | `public.spec.ts` |
| axe (WCAG 2 A/AA): no serious or critical violations on `/en`, `/en/pricing`, `/en/login`, `/en/register` | `public.spec.ts` |
| Register, then scan the lookalike URL `http://kaspi-bonus-kz.xyz/login`: score ≥ 61, the scan appears in history | `journey.spec.ts` |
| A Russian OTP-scam SMS scores ≥ 61 | `journey.spec.ts` |
| Free (0 of 5) → sandbox payment → Pro (0 of 100) | `journey.spec.ts` |
| A Business organization can be created | `journey.spec.ts` |

## 5. Plan acceptance criteria covered by backend tests
| Criterion | Test |
|---|---|
| Anonymous requests are rejected on protected routes | `test_auth.py::test_protected_routes_reject_anonymous` |
| CSRF is required for cookie mutations | `test_auth.py::test_csrf_required_for_cookie_mutations` |
| Refresh-token reuse revokes the token family | `test_auth.py` |
| SSRF: private, loopback, metadata and rebinding cases are blocked | `test_safenet.py` |
| A homoglyph URL scores High; `https://kaspi.kz` scores Low | `test_scans.py::test_homoglyph_url_high_and_official_low` |
| A QR code is decoded without opening the URL | `test_scans.py::test_qr_decodes_without_opening` |
| The 6th Free scan returns 429 | `test_scans.py::test_free_quota_sixth_scan_429` |
| A duplicate webhook is a no-op | `test_billing.py::test_duplicate_webhook_is_noop` |
| Bad or stale webhook signatures are rejected | `test_billing.py::test_webhook_signature_rejections` |
| Cross-tenant access returns 404 | `test_orgs_admin.py::test_cross_tenant_isolation_returns_404`, `test_scans.py::test_cross_user_isolation` |
| API-key scans are rate-limited; a revoked key fails | `test_orgs_admin.py::test_api_key_scan_rate_limit_and_revoke` |
| Admin endpoints return no scan content; admin mutations are audited | `test_orgs_admin.py::test_admin_cannot_read_scan_content_and_mutations_are_audited` |
| The PDF renders Kazakh text | `test_assistant_reports.py::test_pdf_requires_plan_and_renders_kazakh` |
| The assistant works with no LLM configured | `test_assistant_reports.py::test_assistant_kb_mode_without_llm` |
| A prompt-injection attempt is flagged and the LLM is skipped | `test_assistant_reports.py::test_assistant_prompt_injection_is_flagged_and_llm_skipped` |
| The model artifacts load and inference keeps its contract | `test_ml.py` |
| The website scanner fetches once through SafeNet; blocked targets and network errors become limitations | `test_website_and_notifications.py` |
| Notifications: list, unread filter, mark read, read-all; another user gets 404 | `test_website_and_notifications.py::test_notifications_list_read_and_isolation` |
| Dashboard numbers match DB queries; the top indicators carry localized titles | `test_orgs_admin.py::test_dashboard_matches_db` |
| `CORS_ORIGINS` is accepted as a comma list or a JSON list from the environment | `test_config.py` |

## 6. Performance (k6 0.57 in Docker, against local uvicorn)
- **Smoke** (`tests/k6/smoke.js`, 1 VU × 5 iterations): 25/25 checks passed, 0% failed requests, p95 18.44 ms. A re-run against the compose backend on 2026-11-26 gave 25/25 checks, 0 of 20 requests failed, p95 14.57 ms.
- **Load** (`tests/k6/load.js`, 10 VUs for 1 minute, message scans through an API key): 60 requests, 0 failed, checks 100%.
  - Messages without links: p95 416 ms (target < 800 ms).
  - Messages with links (live DNS/TLS checks): p95 1.53 s (target < 5 s).

## 7. Containers
- `docker compose config` is valid.
- `docker compose build`: `scamshield-backend:latest` (about 2 GB, including Tesseract and OpenCV) and `scamshield-frontend:latest` both build.
- `docker compose up --build -d` (default profile) brings up db, redis, backend and frontend, and all four report **healthy**.
  - `GET /api/v1/health/ready` returns 200.
  - `/ru`, `/kk/pricing`, `/en/login` and `/ru/app` return 200 through the frontend container.
  - A guest URL scan through the frontend proxy (with the CSRF token) returns score 90, critical, `stored=false`. The same request without the token is rejected with 403 `csrf_failed`.
  - The Playwright suite passes against this stack (14/14).
- **Bug found and fixed:** the first `up` failed because the backend container exited on start. pydantic-settings parsed the plain `CORS_ORIGINS=http://localhost:3000` value as JSON. The field is now `Annotated[list[str], NoDecode]`, the validator accepts both forms, and `tests/test_config.py` covers this.
- The `proxy` (Nginx) and `monitoring` (Prometheus, Grafana) profiles were **not** brought up.

## 8. ML (synthetic data, see `ml/model_card.md`)
| Model | Test n | Accuracy | Precision | Recall | F1 | ROC-AUC |
|---|---|---|---|---|---|---|
| Message (TF-IDF + calibrated LinearSVC, threshold 0.88) | 1135 | 0.744 | 0.683 | 0.691 | 0.687 | 0.863 |
| URL (Logistic Regression, lexical features) | 964 | 0.947 | 1.000 | 0.715 | 0.834 | 0.996 |

These numbers do not describe real-world performance.

**AI evals** (`uv run --project backend python evals/run_evals.py`, synthetic set, threshold 61): detection TP 10, FP 0, TN 8, FN 0 (precision 1.0, recall 1.0). Prompt-injection detection 6/6, output validator 5/5, no failures. The set is small and synthetic, so these are regression checks, not quality estimates.

**Monte Carlo schedule estimate** (`scripts/monte_carlo.py`, 10,000 runs, seed 42): mean 77.1 person-days, P50 76.9, P80 81.9, P95 86.7. The inputs are planning assumptions, not measured effort.

## 9. Security scans (2026-11-26, local)
| Tool | Scope | Result |
|---|---|---|
| npm audit 11.x | `frontend` (all dependencies) | 0 vulnerabilities |
| pip-audit (via `uvx`) | `uv export --no-dev` requirements | No known vulnerabilities |
| Gitleaks 8.21.2 (Docker, default rules) | Every file Git would commit (`git ls-files --others --cached --exclude-standard`) | No leaks found |
| Trivy 0.57.1 `fs` (vuln, misconfig, secret; HIGH/CRITICAL) | Same file set | No findings |
| Trivy 0.57.1 `image` (HIGH/CRITICAL, fixable) | `scamshield-backend`, `scamshield-frontend` | 0 after the fixes below |

The first image scan found 7 fixable HIGH findings, and both were fixed:
- **Backend:** libzstd1 CVE in the Debian base. The Dockerfile now runs `apt-get upgrade`.
- **Frontend:** brace-expansion and undici, inside the npm that ships with the Node base image. The runtime stage now removes npm, npx and corepack, because it only runs `node server.js`.

After the rebuild, the stack stayed healthy and e2e passed 14/14.

The gitignored `backend/.env.dev-seed`, which holds the generated demo passwords, is outside the scanned set by design and is never committed.

## 10. Not verified / open
- GitHub Actions workflows (`ci.yml`, `security.yml`) have never run (no remote yet).
- The Grafana dashboard and the Nginx profile were configured but not exercised in a running stack.
- The live network paths of the scanners (RDAP, Safe Browsing, URLhaus, real website fetches) are only covered by the opt-in `-m network` suite and manual checks.
- No native-speaker review of the Kazakh text (`docs/i18n-review.md`).
- No user acceptance testing with real participants.
