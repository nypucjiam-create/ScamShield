# Project charter: ScamShield KZ

> Fields marked **TO BE COMPLETED WITH REAL PARTICIPANTS** require real names, signatures or decisions. Nothing here records an approval that has not happened.

| Field | Value |
|---|---|
| Project | ScamShield KZ: "Check. Protect. Prevent." |
| Type | Educational SaaS MVP (IT project management course, 15 weeks) |
| Sponsor | TO BE COMPLETED WITH REAL PARTICIPANTS |
| Project manager | TO BE COMPLETED WITH REAL PARTICIPANTS |
| Start / target MVP date | TO BE COMPLETED WITH REAL PARTICIPANTS |

## Problem
Kazakhstan residents and small businesses receive fake bank, delivery, government-service and marketplace messages that ask for codes, card details or prepayment. Most people have no quick way to check a link or message before they act, especially in Kazakh.

## Objectives (to be confirmed by the sponsor)
1. Ship an MVP that checks URLs, messages, QR codes, websites, emails and ads in KK/RU/EN and explains every finding.
2. Keep every score explainable: each point of risk is traced to an indicator with evidence.
3. Offer three plans (Free / Pro 2,990 ₸ / Business 19,990 ₸) with a working sandbox checkout.
4. Meet the security baseline: OWASP Top 10 mapping, SSRF protection, no raw sensitive input stored.

## Scope
**In:** six scanners, risk engine, ML classifiers, optional LLM explanations, accounts and RBAC, subscriptions (sandbox), Business workspace and API, admin panel, Docker, CI, tests, documentation.
**Out:** real payment provider, mobile apps, browser extension, malware sandbox, deepfake detection, Telegram bot.

## Deliverables
Working application (repository), verification record, architecture decisions, threat model, PM document set, final presentation.

## Constraints
Course time box; no budget for paid APIs; no licensed Kazakh/Russian scam corpus; legal pages must be reviewed by a lawyer before launch; no claims of partnership with banks or government bodies.

## Assumptions
Prices and limits are business hypotheses. A small team of 1–4 students. Local or student-tier hosting only.

## Risks
See [raid-log.md](raid-log.md). Related: [business-case.md](business-case.md), [wbs.md](wbs.md), [raci.md](raci.md), [release-plan.md](release-plan.md).

## Success criteria
All MVP acceptance criteria verified with real command output in [../qa/mvp-verification.md](../qa/mvp-verification.md).

## Approval
| Role | Name | Signature / date |
|---|---|---|
| Sponsor | TO BE COMPLETED WITH REAL PARTICIPANTS | |
| Project manager | TO BE COMPLETED WITH REAL PARTICIPANTS | |
| Instructor | TO BE COMPLETED WITH REAL PARTICIPANTS | |
