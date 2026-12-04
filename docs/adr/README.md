# Architecture Decision Records

Format: context → decision → consequences. Status is one of Proposed / Accepted / Superseded / Open.

| # | Decision | Status |
|---|---|---|
| 0001 | Modular monolith: FastAPI backend + Next.js frontend, one Postgres | Accepted |
| 0002 | Deterministic risk engine (noisy-OR over a weighted indicator catalog); ML is one capped indicator | Accepted |
| 0003 | LLM is optional and explain-only; template fallback when `LLM_PROVIDER=none` | Accepted |
| 0004 | SafeNet: passive scanning with IP-pinned connections (SSRF / DNS-rebinding defence) | Accepted |
| 0005 | Store a redacted excerpt + hash, never raw scan input; uploads processed in memory | Accepted |
| 0006 | Cookie auth (short JWT + rotating opaque refresh) with double-submit CSRF; API keys for B2B | Accepted |
| 0007 | Sandbox payment provider behind a `PaymentProvider` interface; HMAC-signed idempotent webhooks | Accepted |
| 0008 | Tenant isolation in the application layer (404 for foreign objects); Postgres RLS later | Accepted (RLS: Open) |
| 0009 | Synthetic KK/RU/EN training data, clearly labelled, until a licensed corpus exists | Accepted |
| 0010 | Hosting region / Kazakhstan data localisation | **Open** — needs legal input |
| 0011 | Frontend i18n via `/[locale]` segment with typed dictionaries; client-rendered app area; CSP with `'unsafe-inline'` for now | Accepted |

## 0001 Modular monolith
*Context:* one small team, a 15-week course, many features. *Decision:* a single FastAPI service split into modules (`router → service → models`) plus a Next.js UI that proxies `/api/*` so cookies stay same-origin. *Consequences:* simple deploys and transactions; module boundaries are kept by convention.

## 0002 Deterministic risk engine
*Decision:* score = `100 · (1 − Π(1 − wᵢ·sᵢ))` over catalog indicators; thresholds 20/40/60/80 in `system_settings`; ML weight capped at 0.6 so a model alone cannot produce Critical. Evidence coverage is the share of planned checks that ran, not a probability. *Consequences:* explainable, testable, tunable by admins; needs curated weights.

## 0003 Explain-only LLM
*Decision:* the LLM receives computed findings and may only rephrase them; untrusted content goes in a delimited, redacted block; outputs with unknown indicator codes or new URLs/phones are rejected. *Consequences:* the product works fully offline; generative quality depends on a configured provider.

## 0004 SafeNet
*Decision:* http/https on 80/443 only; resolve once, reject private/loopback/link-local/CGNAT/metadata ranges, connect to the validated IP with SNI set to the host; manual redirects (max 3) re-validated; size and time caps. *Consequences:* no page JavaScript, no crawling, no intrusive probing.

## 0005 Data minimisation
*Decision:* raw messages/emails/images are not persisted; only a redacted ≤500-char excerpt, a hash and findings. Retention per plan (7/90/365 days). Admin endpoints never return scan content.

## 0006 Auth
*Decision:* argon2id; 15-min JWT in an httpOnly cookie; 14-day rotating refresh with reuse detection; CSRF double-submit for cookie requests; `X-API-Key` (HMAC-hashed, shown once) for org API access.

## 0007 Payments
*Decision:* only a local sandbox provider ships. The sandbox checkout page has demo card fields for realism, but the full number and CVV never leave the browser: only last 4 digits, length and expiry are sent, checked and dropped, never stored (`backend/app/modules/billing/sandbox.py`). Real providers plug into the same interface after a separate security and legal review.

## 0008 Tenant isolation
*Decision:* every org query goes through membership checks; foreign IDs return 404. Cross-tenant tests guard it. RLS is a hardening follow-up.

## 0009 Synthetic data
See `datasets/README.md` and `ml/model_card.md`. Metrics on synthetic data are not real-world performance.

## 0010 Hosting and data localisation — Open
Personal data of Kazakhstan residents may need to be stored in Kazakhstan (Law No. 94-V "On Personal Data and Their Protection"). The hosting decision is deferred until legal review; see `docs/security/kz-compliance-notes.md`.

## 0011 Frontend i18n and rendering
*Decision:* `/{kk|ru|en}/…` routes with typed TypeScript dictionaries (Russian default). Marketing pages are statically generated; the app area is client-rendered over the cookie API (`cacheComponents` off). CSP currently allows `'unsafe-inline'` scripts for the theme bootstrap; moving to nonces is a tracked follow-up.
