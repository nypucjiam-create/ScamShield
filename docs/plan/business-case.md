# Business case and financial model (assumption-based)

> **All figures are assumptions for planning, not observed data.** There are no customers, revenue or market measurements yet. Replace each assumption with sourced numbers before using this for a real decision.

## Value proposition
- **Individuals:** check a link or message in seconds, in their own language, with a plain explanation and next steps.
- **Small businesses:** protect staff and customers; shared history, API for their support desk, reports.

## Pricing (hypotheses stored in the database, editable by admins)
| Plan | Price / month | Main limits |
|---|---|---|
| Free | 0 ₸ | 5 checks/day; URL, message, QR; 7-day history |
| Pro | 2,990 ₸ | 100 checks/day; all scanners; PDF; 90-day history |
| Business | 19,990 ₸ | 1,000 pooled checks/day; 10 seats; API; 365-day history |

## Cost model (monthly, assumptions)
| Item | Assumption | KZT |
|---|---|---|
| VPS 4 vCPU / 8 GB (app + DB) | A1 | to be quoted |
| Backups / object storage | A2 | to be quoted |
| Domain + TLS | A3 | to be quoted |
| Optional LLM API | per 1k explanations | to be quoted |
| Optional reputation APIs | free tiers first | 0 |
| Support / maintenance time | hours × rate | to be estimated |

## Formulas
- Monthly revenue = `Pro_users × 2,990 + Business_orgs × 19,990`
- Gross margin = `(Revenue − Variable costs) / Revenue`
- Break-even subscribers (Pro-equivalent) = `Fixed costs / (2,990 − variable cost per Pro user)`
- ROI (12 months) = `(Total benefit − Total cost) / Total cost`
- Free→paid conversion and churn are **unknown**; model 1%, 3% and 5% scenarios.

## Scenario table (fill in when costs are quoted)
| Scenario | Free users | Conversion | Pro users | Business orgs | Revenue | Costs | Result |
|---|---|---|---|---|---|---|---|
| Pessimistic | | 1% | | | | | |
| Base | | 3% | | | | | |
| Optimistic | | 5% | | | | | |

## Non-financial benefits
Public awareness of fraud schemes, Kazakh-language security content, a reusable risk engine for future channels (Telegram bot, browser extension).

## Decision
TO BE COMPLETED WITH REAL PARTICIPANTS
