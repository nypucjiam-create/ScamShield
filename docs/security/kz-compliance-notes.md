# Kazakhstan compliance notes

> **DRAFT — REQUIRES LEGAL VERIFICATION.** These notes are an engineering checklist, not legal advice. They must be reviewed by a qualified lawyer in Kazakhstan before launch.

Relevant law (to be verified by counsel): Law of the Republic of Kazakhstan No. 94-V "On Personal Data and Their Protection" and related regulations.

Text review of the privacy notice and terms against the code and Law 94-V (not a lawyer's opinion): [docs/legal/review-2026-12-04.md](../legal/review-2026-12-04.md).

| Topic | What the product does today | Open question for counsel |
|---|---|---|
| Consent | Registration requires accepting the terms and privacy notice (both marked DRAFT) | Exact consent wording; are separate consents needed? |
| Data minimisation | Raw scan inputs are not stored; redacted excerpt + hash only; uploads processed in memory | Is a redacted excerpt still personal data? |
| Localisation | Not decided (ADR 0010) | Must the database be hosted in Kazakhstan? |
| Cross-border transfer | Optional LLM / reputation APIs may be abroad; off by default; inputs are redacted first | Is redacted text a cross-border transfer requiring consent? |
| Retention & deletion | 7/90/365-day retention per plan; account deletion anonymises the user | Required minimum/maximum periods |
| Breach notification | Audit log and structured logs exist; no formal process yet | Notification deadlines and recipients |
| Brand names | Registry of KZ brands used only to detect impersonation; UI states no affiliation | Trademark use review |
| Payments | Sandbox only; the demo form sends only last 4 digits and expiry, which are checked and not stored; no full card number or CVV leaves the browser | Requirements for a real acquirer integration |
