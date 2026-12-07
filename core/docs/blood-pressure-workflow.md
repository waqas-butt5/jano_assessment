# Blood pressure grading and safety profile

Implemented November 24, 2026. This implements the user-confirmed adult high-BP routing policy. It does not add new pregnancy, pediatric, low-BP or mental-health grading rules.

## Safety background

OpenAPI `1.0.0-draft.15` accepts optional `Context.patient.pregnancy_status` (`pregnant`, `postpartum`, `not_pregnant`, `unknown`, or null) and `age_days` (nonnegative integer or null). Date of birth remains excluded. Backend integration must supply current verified values rather than infer current pregnancy from old notes. The existing context schema version remains accepted; the optional API additions are versioned in OpenAPI.

For an adult female without a definite backend pregnancy/postpartum status, the first question asks whether she is currently pregnant. Explicit yes/no/unsure answers are stored in the consultation's private `safety_profile`, with the original message ID and timestamp. They override the rule context without overwriting the backend record. Ambiguous answers are clarified; unknown is preserved with a review flag, not converted to not_pregnant. Existing supported text emergency rules run before this clarification. This parser intentionally accepts explicit answers rather than inferring from arbitrary prose.

Known non-pregnant adults use the confirmed adult policy. Adult male profiles also use it unless explicitly marked pregnant/postpartum. Other or unknown profiles do not automatically receive the new confirmed adult L3 mapping. Exact pediatric-age and postpartum workflows still require separate completion.

## Confirmed adult high BP

| Valid completed repeat | Result |
| --- | --- |
| SBP >=180 OR DBP >=120 mmHg | L3: stop routine intake, emit alert, asynchronously generate S/O handoff |
| Otherwise SBP >=140 OR DBP >=90 mmHg | L2: notify backend and continue the normal workflow |
| Neither high-BP threshold remains met | No new high-BP alert; preserve the readings and evaluate other findings separately |

The first abnormal reading requests confirmation. HTTP repeats must link to original measurements and come from an abnormal confirmation sequence. A new unlinked reading resets BP counters; old counts cannot turn it into an already-confirmed L3. A new abnormal component in the valid paired repeat still counts as the repeat, so either SBP or DBP can trigger L3. Failed/incomplete results do not qualify as completed confirmation for this new grading branch.

Known critical rules retain precedence; supported dangerous text signals can interrupt at any point. This is not a complete symptom-plus-BP emergency evaluator. Pregnancy, pediatric and low-BP rules remain separate; current pregnancy severe thresholds retain the pre-existing behavior pending the clinical clarifications.

## HTTP behavior

L2 retains the current stage. L3/L4 enter `escalated`, clear routine questions/measurement tasks, send independent alerts and queue retryable S/O-only handoff summaries without patient confirmation. Backend personnel notifications and downstream care are separate responsibilities.

Patient-message responses may redisplay an existing pending repeat task. They cannot create a new repeat task: service-side task identity and linkage checks enforce this distinction.

## Verification

`tests/core/test_blood_pressure_grading.py` covers adult threshold boundaries, first versus repeated values, single-component thresholds, reset of old counts, population separation, pregnancy answers and provenance, ambiguous input, critical-text precedence, schema validation, and the alert/summary handoff. It uses deterministic model and backend substitutes.

Pediatric age/sex/height reference classification is now implemented separately: see [Pediatric BP reference](pediatric-blood-pressure.md). This does not enable a new pediatric Stage2-to-L3 mapping.
