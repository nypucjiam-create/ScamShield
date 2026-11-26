# Release plan and schedule estimate

Course time box: 15 weeks. Week numbers are the plan, not recorded history.

| Release | Weeks | Content | Exit criteria |
|---|---|---|---|
| R0 Inception | 1–2 | Charter, requirements, architecture, backlog | Charter approved (TO BE COMPLETED WITH REAL PARTICIPANTS) |
| R1 Foundation (M1) | 3–4 | Auth, RBAC, i18n, design system | Auth tests green, 3 locales |
| R2 Core security (M2) | 5–7 | URL/message/QR, risk engine, ML, Free/Pro | Homoglyph ≥ 61, quota 429, sandbox upgrade |
| R3 Extended (M3) | 8–9 | Website, email, ad, assistant, PDF, dashboard | Assistant works without LLM, Kazakh PDF |
| R4 Commercial (M4) | 10–12 | Business, API keys, admin | Cross-tenant 404, audit log |
| R5 Quality (M5) | 13–14 | E2E, k6, CI, monitoring, docs | Verification record complete |
| R6 Demo | 15 | Final presentation, retrospective | Presentation delivered |

## Estimation with Monte Carlo
`scripts/monte_carlo.py` takes three-point (optimistic / most likely / pessimistic) estimates per work package and samples a PERT distribution:

```powershell
uv run --project backend python scripts/monte_carlo.py --runs 10000
```
It prints P50/P80/P95 total effort. The input estimates in the script are planning assumptions; replace them with the team's own estimates.

## Release checklist
- [ ] All CI jobs green on `main`
- [ ] `docs/qa/mvp-verification.md` updated with this release's output
- [ ] Migrations tested up/down
- [ ] Secrets rotated from defaults; `.env` not committed
- [ ] Legal pages reviewed (required before public launch)
- [ ] Rollback plan: previous image tags kept
