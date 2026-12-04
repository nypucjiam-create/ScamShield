# Threat model (STRIDE) and OWASP Top 10 mapping

Scope: browser ↔ Next.js (proxy) ↔ FastAPI ↔ Postgres/Redis, plus outbound passive checks (DNS, TLS, HTTP GET, RDAP) and optional LLM / reputation APIs.

## STRIDE

| Threat | Example | Controls in code | Tests |
|---|---|---|---|
| **S**poofing | Stolen session, credential stuffing | argon2id, lockout, per-IP and per-email rate limits, rotating refresh with reuse detection, generic auth errors | auth tests |
| **T**ampering | Forged payment webhook, CSRF | HMAC-signed webhooks with 5-min window and event idempotency; double-submit CSRF on cookie mutations | billing, CSRF tests |
| **R**epudiation | Admin changes a plan and denies it | Append-only `audit_logs` for auth, roles, plans, orgs, keys, settings, payments | admin tests |
| **I**nformation disclosure | Admin reads users' messages; secrets in logs | Raw inputs never stored; redaction (PAN/Luhn, IIN, phones, emails, OTPs, IBAN) before DB/logs/LLM; admin API has no content fields; 404 for foreign objects | redaction, tenant, admin-privacy tests |
| **D**enial of service | Huge uploads, slow targets, quota abuse | Size caps, pixel limits, 5 s timeouts, 512 KB body cap, daily quotas in the DB transaction, API key 60 req/min | quota tests, k6 |
| **E**levation of privilege | Member calls owner endpoints; SSRF into internal network | Central `Principal` + role/entitlement deps (deny by default); SafeNet blocks private/metadata ranges and pins the validated IP | RBAC, `test_safenet.py` |

## OWASP Top 10 (2021)

| Risk | Mitigation |
|---|---|
| A01 Broken access control | Role/entitlement/org dependencies on every route, 404 for foreign IDs, cross-tenant tests |
| A02 Cryptographic failures | argon2id; HMAC-SHA256 for API keys and webhooks with server-side pepper/secret; no card data stored (the sandbox form sends only last 4 digits and expiry, which are dropped after a check) |
| A03 Injection | SQLAlchemy parameterised queries; React escaping, no raw HTML from users or LLM |
| A04 Insecure design | Explain-only LLM, passive-only scanner, data minimisation (ADR 0003–0005) |
| A05 Security misconfiguration | Security headers + CSP, CORS allowlist, non-root containers, `/metrics` not routed publicly |
| A06 Vulnerable components | pip-audit, npm audit, Trivy, Dependabot (`.github/`) |
| A07 Identification & auth failures | Lockout, rate limits, short-lived tokens, single-use hashed reset tokens |
| A08 Software & data integrity | Signed webhooks, artifact SHA-256 recorded in `model_versions`, lockfiles |
| A09 Logging & monitoring failures | Structured JSON logs with request IDs (redacted), audit log, Prometheus metrics |
| A10 SSRF | SafeNet (ADR 0004) with a bypass test corpus |

## Known gaps
- CSP still allows `'unsafe-inline'` scripts (ADR 0011).
- Rate limiting falls back to in-process memory when Redis is not configured (not shared across workers).
- No external penetration test has been performed.
- Trivy image scan in CI is report-only until the baseline is triaged.
