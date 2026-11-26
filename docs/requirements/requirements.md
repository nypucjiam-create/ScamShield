# Requirements

## Functional requirements
| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-01 | A guest can check a URL or message on the landing page without registering; results are not stored | Must | Done |
| FR-02 | A user can register, log in, log out, reset a password and manage sessions | Must | Done |
| FR-03 | A user can check a URL; the result shows score, category, indicators, evidence, limitations and recommendations | Must | Done |
| FR-04 | A user can check a message (SMS / messenger text) in KK, RU or EN | Must | Done |
| FR-05 | A user can upload a QR image; the payload is shown and never opened | Must | Done |
| FR-06 | Pro users can check a website, an email (.eml) and an ad (text or screenshot with OCR) | Should | Done |
| FR-07 | A user sees history with filters and can delete scans; export CSV; Pro exports PDF | Must | Done |
| FR-08 | Daily quotas per plan; exceeding returns a clear message with reset time | Must | Done |
| FR-09 | A user can upgrade via sandbox checkout, downgrade and cancel | Must | Done |
| FR-10 | A Business owner can create an organization, invite members, assign roles and share history | Must | Done |
| FR-11 | A Business owner can create and revoke API keys; scans work via `X-API-Key` with rate limits | Must | Done |
| FR-12 | An admin manages users, plans, indicators, thresholds and flags; every change is audited; scan content is never shown | Must | Done |
| FR-13 | An assistant answers fraud questions from a knowledge base; uses an LLM only if configured | Should | Done |
| FR-14 | Interface in Kazakh, Russian and English; light and dark themes | Must | Done |

## Non-functional requirements
| ID | Requirement | Measure | Status |
|---|---|---|---|
| NFR-01 | Performance | Message scan without links p95 < 800 ms at 10 VUs | Met: 416 ms (k6) |
| NFR-02 | Performance with network checks | p95 < 5 s | Met: 1.53 s (k6) |
| NFR-03 | Security | OWASP Top 10 mapping; SSRF test suite green | Met (see threat model) |
| NFR-04 | Privacy | Raw input never stored; redaction before DB/logs/LLM | Met (tests) |
| NFR-05 | Accessibility | WCAG 2.1 AA: no serious/critical axe violations on key pages | Met on 4 pages |
| NFR-06 | Maintainability | Backend coverage ≥ 80% | See verification record |
| NFR-07 | Portability | Runs with Docker Compose | Images build; see verification record |
| NFR-08 | Honesty | Never claims "safe"; shows limitations | Met (UI copy, tests) |

## User stories with acceptance criteria
**US-01 Check a suspicious link.** As a bank customer, I want to paste a link from an SMS so that I know whether to open it.
- Given a lookalike domain such as `kaspi-bonus-kz.xyz`, the score is ≥ 61 and the brand-impersonation indicator is listed.
- Given `https://kaspi.kz`, the result is Low and lists the limitations.

**US-02 Check a message.** As a parent, I want to check a message asking for an SMS code so that I don't lose money.
- A Russian message asking to read out an SMS code scores ≥ 61 and recommends calling the bank via the number on the card.

**US-03 Upgrade.** As a Free user who hit the limit, I want to upgrade so that I can continue.
- After a sandbox payment the plan is Pro and the daily limit is 100; repeating the webhook does not double-charge.

**US-04 Team workspace.** As a shop owner, I want my staff to share checks so that we spot repeated scams.
- Members see the organization's history; a user from another organization gets 404.

**US-05 API.** As a developer at a business, I want to call the API from our helpdesk.
- A valid key returns a result; a revoked key fails; more than 60 requests/min returns 429.

**US-06 Admin without snooping.** As an admin, I want to manage plans and indicators without seeing users' private messages.
- Admin endpoints return no scan content; each change appears in the audit log.

The backlog for GitHub Projects is in [backlog.csv](backlog.csv).
