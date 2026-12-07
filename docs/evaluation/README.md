# Recorded GLM and Qwen evaluation scores

These are the latest complete scored batches available in the development
project when this snapshot was prepared. Each contains 21 simulated cases.
They are **saved scoring results**, not new model evaluations and not a new
clinical validation of the current delivery code.

| Interview model | Source batch (Asia/Shanghai) | Full readable scores | Structured scores |
|---|---|---|---|
| GLM `glm-5.3-flashx` | 30 November 2026, 15:49:21 batch | [GLM](glm_20261130_154921/scores_summary.md) | [JSON](glm_20261130_154921/scores_summary.json) |
| Qwen `qwen3.8-flash` | 1 December 2026, 10:58:58 batch | [Qwen](qwen_20261201_105858/scores_summary.md) | [JSON](qwen_20261201_105858/scores_summary.json) |

All readable report headings, explanations and column labels are in English;
the saved numeric scores and structured JSON are unchanged by translation.

Each report preserves its existing results and appends three complete sections:

1. Hard gates: individual observed values, requirements and saved verdicts.
2. Clinical quality: the original total, all nine component scores and weights,
   plus patient/physician format and priority/core/conditional coverage details.
3. Engineering: recorded response times, token/cache usage, provider, cost
   completeness, output-validation success, recovery/fallback and question metrics.

Engineering has no invented composite score and is not added to the clinical
total. Missing observations are `N/A`/`null`, never silently zero. HTTP latency
is not isolated model inference time. Incomplete costs do not mean free usage.

The JSON score copies are byte-for-byte copies of the enriched development
summaries. Each `source.json` records source paths and hashes; Markdown evidence
links lead to that provenance map because the full case-level judge evidence
remains in development. Existing source-evidence hard-gate corrections are retained.
Original scores, coverage and attribution were not recalculated during export.

### Attribution review update

The GLM coverage-loss attribution was subsequently reviewed using the same v3
method as Qwen: symmetric model review of all 225 deducted targets, followed
by assistant source-evidence review of all 33 proposed patient/shared allocations.
Its mean estimated patient-attributable loss changed from 1.9 to 0.6 percentage
points per case; its share of total coverage deductions changed from 7.2% to
2.4%. This updates attribution only, not the original clinical scores, coverage,
hard gates or engineering metrics. Earlier attribution versions and item-level
review evidence are retained in development. The GLM snapshot here includes
the reviewed results and review history; the Qwen snapshot is unchanged.

No case profiles, raw consultations, model prompts, credentials or batch/patient
simulator programs are added by these documents. The runnable delivery remains
manual-only; the separately removed Case 3 bundle is no longer included. These historical
batches may differ in prompts/workflows; the reports alone do not establish a
controlled model comparison or real-patient safety/performance.
