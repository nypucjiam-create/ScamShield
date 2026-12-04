# ScamShield KZ

**Check. Protect. Prevent.** ScamShield KZ helps people and small businesses in Kazakhstan check suspicious links, messages, QR codes, websites, emails and ads before they act on them. The interface is in Kazakh, Russian and English.

Each check returns a 0–100 risk score with the evidence behind it, the checks that ran, their limitations and what to do next. **It never declares anything "safe".** A low score means no warning signs were found in the checks that ran.

> Educational MVP built for an IT project management course. It has no affiliation with any bank, telecom operator or government body named in its brand registry. Payments run in **sandbox mode only**. The legal pages are **drafts**.

## What's inside
| Area | Stack |
|---|---|
| Backend | FastAPI, SQLAlchemy 2 (async) + Alembic, PostgreSQL 17, Redis 7 |
| Frontend | Next.js 16 (App Router), React 19, Tailwind 4, `/kk` `/ru` `/en` routes |
| Detection | Rule packs + brand/homoglyph registry + passive DNS/TLS/HTTP checks (SafeNet) + scikit-learn models, combined by a deterministic risk engine |
| AI | Optional, explain-only LLM (`LLM_PROVIDER=none` by default → template explanations and a knowledge-base assistant) |
| Ops | Docker Compose (profiles `proxy`, `monitoring`), Nginx, Prometheus, Grafana, GitHub Actions |

## Quick start (local development)
Requirements: Docker Desktop, [uv](https://docs.astral.sh/uv/), Node 24.

```powershell
Copy-Item .env.example .env        # then replace every "change-me" value with a long random string
docker compose up -d db redis

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.cli seed      # demo accounts are written to backend/.env.dev-seed (gitignored)
uv run uvicorn app.main:app --reload --port 8000

cd ../frontend
npm ci
npm run dev                        # http://localhost:3000/ru
```

Full stack in containers: `docker compose up --build`. To add the proxy and monitoring services: `docker compose --profile proxy --profile monitoring up --build` (Nginx on :8080, Grafana on :3001).

API documentation: http://localhost:8000/api/docs

## Status
| Feature | Status |
|---|---|
| Registration, login, refresh rotation, password reset (console outbox), sessions, CSRF, lockout, rate limits | Done |
| RBAC: guest, free, pro, business owner/member, admin | Done |
| URL, Message, QR, Website, Email (.eml), Ad (OCR) scanners | Done |
| Risk engine with evidence, coverage, limitations, recommendations (KK/RU/EN) | Done |
| ML: message and URL classifiers (synthetic data), model registry | Done |
| History, filters, CSV export, PDF reports (Kazakh glyphs) | Done |
| Dashboard, notifications, AI assistant (KB mode; LLM mode when configured) | Done |
| Plans Free / Pro 2,990 ₸ / Business 19,990 ₸, quotas, sandbox checkout, signed idempotent webhooks, upgrade/downgrade/cancel | Done |
| Business workspace: orgs, invitations, roles, shared history, API keys, bulk scans | Done |
| Admin panel: users, orgs, subscriptions, payments, audit log, indicators, thresholds, flags, models (no access to scan content) | Done |
| Playwright e2e + axe, k6 smoke/load, CI and security workflows, monitoring config | Done (CI green on GitHub since 2026-12-04) |
| Full `docker compose up` stack (db, redis, backend, frontend all healthy; e2e 14/14 against it) | Verified locally |
| Local security scans: Gitleaks, Trivy fs + images, pip-audit, npm audit | Clean (0 HIGH/CRITICAL) |
| Real payment provider, real email delivery, production hosting | Planned |
| Postgres row-level security, nonce-based CSP | Planned |
| Licensed real-world KK/RU training data | Planned |

The verified results are in [docs/qa/mvp-verification.md](docs/qa/mvp-verification.md).

## Testing
```powershell
cd backend;  uv run pytest -q --cov=app;  uv run ruff check .
cd frontend; npm run lint; npm run typecheck; npm run build
cd frontend; $env:PW_CHANNEL="chrome"; npx playwright test
docker run --rm -i -e BASE_URL=http://host.docker.internal:8000 grafana/k6:0.57.0 run - < tests/k6/smoke.js
```
The Playwright config starts both servers unless `E2E_NO_SERVER` is set. Leave `PW_CHANNEL` unset to use Playwright's bundled Chromium.

## Machine learning
From the repo root, retrain with `uv run --project backend python -m ml.train_message` and `uv run --project backend python -m ml.train_url`, then register the models with `uv run python -m app.cli register-models` (run that one in `backend/`). Training uses the labelled **synthetic** corpus unless you download the public datasets yourself (`datasets/README.md` lists the sources and licences). Read [ml/model_card.md](ml/model_card.md) before you trust any metric.

## Documentation
- [Architecture decisions](docs/adr/README.md)
- [Threat model and OWASP mapping](docs/security/threat-model.md)
- [Kazakhstan compliance notes (draft, needs legal review)](docs/security/kz-compliance-notes.md)
- [Operations runbook](docs/ops/runbook.md)
- [Translation review](docs/i18n-review.md)

## Known limitations
- The ML models are trained on synthetic data, and their metrics are not real-world performance.
- Payments are sandbox only. Email goes to a local console outbox.
- The Kazakh text has not been reviewed by a native speaker.
- `LLM_PROVIDER=none` by default. Generative explanations need a configured provider.
- The CSP allows `'unsafe-inline'` scripts.
- Without Redis, rate limits are per process.
- Backend test coverage is 82% overall, but the network-only paths (reputation APIs, live email/URL lookups) are less covered.
- The Nginx `proxy` and `monitoring` compose profiles have not been run.
- The Trivy image scan in CI only reports and does not fail the build.
- Brand domains and official contacts must be verified before production.

## Security
No secrets are committed; configuration comes from `.env` (see `.env.example`). The scanners are passive: they never run page JavaScript, open attachments, or probe targets. Raw scan input is never stored, only a redacted excerpt and a hash.

## Licence
MIT is intended. No LICENSE file has been added yet; the project owner must confirm before publishing.
