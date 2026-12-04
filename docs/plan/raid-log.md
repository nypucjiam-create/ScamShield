# RAID log (risks, assumptions, issues, dependencies)

Probability and impact: 1 (low) – 5 (high). Score = P × I.

## Risks
| ID | Risk | P | I | Score | Response | Owner | Status |
|---|---|---|---|---|---|---|---|
| R1 | False positives on legitimate businesses damage trust | 3 | 4 | 12 | Evidence-based wording, official-domain mitigation, false-positive report template | PM — Zhumatayev N. | Open |
| R2 | Synthetic training data does not reflect real scams | 4 | 4 | 16 | Rules carry most weight; model card warning; plan licensed data collection | ML — Ashimov A. | Open |
| R3 | Personal-data law violation (localisation, consent) | 3 | 5 | 15 | Data minimisation; drafts marked; legal review before launch (ADR 0010) | PM — Zhumatayev N. | Open |
| R4 | SSRF / abuse of the scanner against internal networks | 2 | 5 | 10 | SafeNet, IP pinning, tests | Backend — Ashimov A. | Mitigated |
| R5 | LLM hallucination or prompt injection | 3 | 3 | 9 | Explain-only design, validator, template fallback | Backend — Ashimov A. | Mitigated |
| R6 | Scope too large for the course time box | 4 | 3 | 12 | Milestones as vertical slices; status matrix in README | PM — Zhumatayev N. | Mitigated |
| R7 | Kazakh translation errors | 3 | 3 | 9 | Native review checklist | PM — Zhumatayev N. | Open |
| R8 | External API limits or outages | 3 | 2 | 6 | Optional adapters, timeouts, limitations shown | Backend — Ashimov A. | Mitigated |
| R9 | Brand registry contains wrong official domains | 2 | 4 | 8 | "Verify before production" flag; admin-editable | PM — Zhumatayev N. | Open |

## Assumptions
| ID | Assumption | Validation |
|---|---|---|
| A1 | Users accept a 0–100 score with explanations | Usability test (planned) |
| A2 | Pro price 2,990 ₸ is acceptable | Willingness-to-pay survey (planned) |
| A3 | Passive checks are enough for an MVP | Evaluation on real samples (planned) |

## Issues
| ID | Issue | Action |
|---|---|---|
| I1 | Backend coverage below the 80% target | Add tests for less-covered modules |
| I2 | CI never ran on GitHub (no remote) | Push to a repository and fix any failures |

## Dependencies
| ID | Dependency | Impact if missing |
|---|---|---|
| D1 | Docker Desktop / Linux host | No local DB or OCR |
| D2 | Real payment provider contract | Paid plans stay sandbox-only |
| D3 | Legal review | Public launch blocked |
| D4 | Optional LLM / reputation API keys | Template explanations only; fewer data sources |
