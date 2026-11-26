# SLO/SLI, DORA, FinOps and LLMOps

> Targets are proposals. There is no production history, so no measured values are reported here except the local k6 results.

## SLI / SLO
| SLI | Source | SLO (proposed) | Local evidence |
|---|---|---|---|
| Availability: share of non-5xx responses | Prometheus `http_requests_total` | 99.5% / 30 days | — |
| Message scan latency (no links), p95 | `http_request_duration_seconds` | < 800 ms | 416 ms (k6, 10 VUs) |
| Scan with network checks, p95 | same | < 5 s | 1.53 s (k6) |
| Explanation fallback rate | app logs | < 5% when LLM enabled | LLM disabled |

Error budget for 99.5%: about 3.6 hours a month. When it is spent, freeze features and fix reliability.

## DORA metrics (how to measure once CI runs on GitHub)
| Metric | Measurement |
|---|---|
| Deployment frequency | Count of successful deploy workflow runs per week |
| Lead time for changes | PR merge time − first commit time |
| Change failure rate | Deploys followed by a rollback or hotfix ÷ all deploys |
| Time to restore | Incident open → resolved (runbook template) |

## FinOps
- Track monthly cost per component (VPS, storage, LLM API) against the [business case](../plan/business-case.md).
- Unit cost = monthly cost ÷ checks performed.
- LLM is off by default; when enabled, cap tokens per explanation and fall back to templates.

## LLMOps
- Provider and model are configuration (`LLM_PROVIDER`, `LLM_MODEL`).
- Every LLM explanation is validated; rejected outputs fall back to templates and are logged.
- Re-run `evals/run_evals.py` after any prompt or model change; keep results in `evals/results/`.
