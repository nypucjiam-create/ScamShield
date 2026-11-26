# Work breakdown structure

Status reflects the repository state; see [../qa/mvp-verification.md](../qa/mvp-verification.md) for evidence.

```
1 ScamShield KZ MVP
├── 1.1 Project management
│   ├── 1.1.1 Charter, business case, stakeholder register
│   ├── 1.1.2 WBS, release plan, RACI, RAID log, Monte Carlo estimate
│   └── 1.1.3 Status reporting, final presentation
├── 1.2 Foundation (M1)                     ✔
│   ├── 1.2.1 Repository, Docker Compose, configuration
│   ├── 1.2.2 Data model, migrations, seed
│   ├── 1.2.3 Authentication, RBAC, CSRF, rate limiting
│   └── 1.2.4 Design system, i18n KK/RU/EN, marketing and auth pages
├── 1.3 Core security (M2)                  ✔
│   ├── 1.3.1 SafeNet (SSRF-safe networking)
│   ├── 1.3.2 URL, message, QR scanners
│   ├── 1.3.3 Risk engine, indicator catalog, brand registry, redaction
│   ├── 1.3.4 Synthetic dataset, message and URL models, model card
│   └── 1.3.5 History, CSV, quotas, sandbox checkout
├── 1.4 Extended functionality (M3)         ✔
│   ├── 1.4.1 Website, email, ad (OCR) scanners
│   ├── 1.4.2 LLM layer with guardrails, assistant
│   └── 1.4.3 PDF reports, dashboard, notifications
├── 1.5 Commercial SaaS (M4)                ✔
│   ├── 1.5.1 Plan changes, billing history
│   ├── 1.5.2 Organizations, invitations, roles, API keys, bulk
│   └── 1.5.3 Admin panel, audit log
└── 1.6 Quality and deployment (M5)         ✔ (CI run on GitHub pending)
    ├── 1.6.1 Unit/integration, e2e + axe, k6
    ├── 1.6.2 CI and security workflows, Dockerfiles
    ├── 1.6.3 Monitoring, Nginx
    └── 1.6.4 Documentation and verification record
```

## WBS dictionary (sample)
| ID | Work package | Deliverable | Acceptance |
|---|---|---|---|
| 1.3.1 | SafeNet | `backend/app/scanners/safenet/` | `test_safenet.py` green |
| 1.3.3 | Risk engine | `backend/app/risk/` | homoglyph URL ≥ 61, official domain Low |
| 1.5.2 | Organizations | `backend/app/modules/orgs` | cross-tenant access returns 404 |
| 1.6.1 | E2E | `frontend/e2e/` | 14 Playwright tests pass |
