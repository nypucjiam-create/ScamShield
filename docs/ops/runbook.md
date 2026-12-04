# Operations runbook

## Services
| Service | Port (local) | Health |
|---|---|---|
| frontend (Next.js standalone) | 3000 | `GET /ru` |
| backend (FastAPI) | 8000 | `GET /api/v1/health/live`, `/api/v1/health/ready` (checks DB) |
| db (Postgres 17) | 55432 (container 5432) | `pg_isready` |
| redis | 6379 | `redis-cli ping` |
| nginx (`--profile proxy`) | 8080 | proxies to frontend, blocks `/metrics` |
| prometheus / grafana (`--profile monitoring`) | 9090 / 3001 | dashboard "ScamShield KZ — API" |

All compose ports bind to 127.0.0.1 except nginx.

## Before a demo or a test run (check the environment first)
Added after the [2026-12-04 incident](../qa/postmortems/2026-12-04-db-auth.md): with Docker stopped, a native PostgreSQL 18 Windows service on port 5432 answered instead of the compose database, and register/login returned 500. Fix (same day): the compose database is now published on host port **55432**, so a native PostgreSQL on 5432 no longer collides with it. A backend run outside Docker connects to `localhost:55432`.

```powershell
docker info --format '{{.ServerVersion}}'            # must print a version; otherwise start Docker Desktop
docker compose up -d --build
Get-NetTCPConnection -LocalPort 55432 -State Listen | ForEach-Object { (Get-Process -Id $_.OwningProcess).Path }
# expected: com.docker.backend / wslrelay
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready   # checks.database must be "ok" before you start
```

## Proposed SLOs (targets, not measured history)
| SLI | Target |
|---|---|
| API availability (non-5xx share, 30 days) | 99.5% |
| Message scan latency without links, p95 | < 800 ms |
| URL/message scan with live network checks, p95 | < 5 s |

Grafana panels: requests/s, 5xx share, p95 by route, scan p95.

## Routine jobs
- `python -m app.cli purge-expired`: deletes scans past their plan retention (run daily).
- Subscription expiry runs in the same daily job.
- `python -m app.cli register-models` after retraining.

## Incident template
1. Detect: alert or user report (record the error ID shown in the UI).
2. Triage: severity (S1 outage, S2 degraded scans, S3 cosmetic).
3. Mitigate: roll back the image tag, disable a feature flag in Admin → Settings, or set `SCAN_NETWORK_ENABLED=false`.
4. Communicate: status note to affected organizations.
5. Post-mortem within 5 working days: timeline, root cause, actions (blameless).

## Backups
`pg_dump` the `scamshield` database daily; test a restore monthly. (No production environment exists yet.)
