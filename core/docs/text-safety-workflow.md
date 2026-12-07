# Text safety workflow

The HTTP orchestration layer checks each patient message and every baseline or additional measurement. Numerical measurement rules and local explicit text rules remain independent of the model and execute first. Device media is retained for physician review, not interpreted by the AI.

Structured screening uses model-screen-v10-2026-12-02. It receives the complete current transcript, authorized background, per-rule evidence requirements and unresolved concerns. Patient quotes and device references are validated separately. Measurement-only evidence never establishes a symptom or negates reported danger; numerical decisions belong to the measurement rules.

The validator checks each candidate separately. An alert uses the highest complete alternative up to the model's suggested level. Unknown conditions in other alternatives or at a higher level do not block an established trigger. Rejected candidates retain their validation reasons in the safety audit. When no rule is confirmed, ask focused safety questions about decision-relevant missing evidence. RF006 uses the dynamic topic and no-progress policy below. Other candidates retain their existing single focused clarification. Unresolved risk remains unknown for later reassessment and physician review.

A rule with a single catalog trigger still requires the model to confirm the meaning of the complete trigger. An explicit need for clarification retains that candidate as unresolved.

If an invalid candidate leaves no confirmed alert, the screen receives one internal repair attempt with validation feedback. After that attempt, the service can ask a focused question about a valid unresolved candidate. If no usable screen remains, the service records the unavailable check and continues intake. Each new patient message is screened again. Unresolved concerns and unavailable checks appear in summary outstanding_questions.

Safety checks retain both model attempts, their statuses, validated decisions, rule versions and fixed rejection descriptions. Do not place raw provider errors or patient quotes in operational logs. Model output is evidence extraction, not proof of medical correctness. Local and numeric alerts still execute immediately even when the provider is unavailable.

Definitions: core/interview/clinical_rules/red_flag_rules.json, text_safety_requirements.json and text_red_flag_patterns.json. Output validation: core/app/text_safety.py. Orchestration: core/app/interview_engine.py. Prompt: core/interview/prompts/text_safety_screen.txt.

## Evidence continuity and formatting

Equivalent apostrophes, quotation marks, Unicode composition and whitespace are normalized for comparison only. Original patient text and model output remain unchanged in audit records. Negation, symptoms and numeric content are not rewritten.

Unresolved rules retain a last_patient_turn_id checkpoint and validated condition statuses. A later sufficient label must cite patient evidence after that checkpoint for the conditions newly needed by at least one complete trigger alternative. Reusing only old quotes or repeating an identical quote cannot promote unknown to confirmed. Unrelated new finding-level references do not replace missing condition-level evidence. A valid new alternative trigger remains eligible. Previously failed technical checks do not advance the clinical checkpoint, so later repaired output may use already-received evidence after the last valid checkpoint without asking the patient to repeat it.

The checkpoint verifies evidence freshness and provenance, not the medical semantics of a quotation. Whether a new statement actually establishes the clinical condition still depends on the model and supplied clinical definitions. Local explicit text rules and numerical measurement rules remain independent.

Local text rules use text-safety-2026-11-30-negation-v3. Negation covers a complete symptom-list clause rather than a 100-character window. Contrast markers, sentence boundaries and explicit new subject/predicate clauses end its scope. Every occurrence of a trigger is checked, so an earlier denial cannot hide a later positive report. This deterministic scope handling is not a general language-understanding guarantee.

## RF006 Monica email clarification integrated 30 November 2026

The email is proposed clarification wording, locally integrated rather than a newly issued original protocol. Both Word copies identify this status. Catalog version: monica_red_flags_email_clarification_2026_11_30. Evidence version: text-evidence-2026-12-01-followup-v6.

L3 alternatives are independent: new/worsening AND clinically unexplained breathlessness; disproportionate breathlessness; new reduced exercise tolerance; hemoptysis; persistent wheeze; or low current oxygen. Newness plus mild stair-climbing symptoms alone is not sufficient. Ordinary proportional exertion, usual baseline and complete rest recovery do not automatically establish L3 without other concerns. Rest improvement does not exclude L3; no fixed recovery time or exercise threshold is invented.

A report of wheezing or a whistling sound leaves persistence unknown until the patient describes the pattern. The validator keeps common standalone reports as unknown even if the model marks them as confirmed. When persistence is the unresolved issue, the focused question asks whether the sound is continuous or comes and goes.

Screening dimensions (onset/progression, usual baseline, exertion/activity impact, recovery/current symptoms, associated red flags and recorded vitals) guide focused questioning. They are not cumulative escalation requirements. Informational *_assessed conditions indicate answered dimensions, not red flags. One sufficiently supported alternative takes precedence over other unknowns. Explicit current respiratory emergency severity/instability supports L4 immediately; present breathlessness alone does not, and similar historical episodes cannot exclude L4.

There is no fixed two- or three-round RF006 classification cap. Ask only distinct unanswered decision-relevant topics; skip answered dimensions. Each topic is asked once to avoid repetitive loops. Two consecutive focused answers without new supported relevant facts stop focused follow-up as an engineering anti-loop safeguard, not a clinical classification rule. Preserve unknowns and continue ordinary intake; never upgrade or declare negative merely because rounds have elapsed. Subsequent supported facts are reassessed. Other rules keep their prior question policy. Confirmed L3/L4 overrides question budgets and no-progress safeguards.

State retains safety_clarification_topics, safety_followup_no_progress, pending_safety_clarification_rule and fixed followup_deferred_reason alongside condition evidence. Topics and counters are internal; the HTTP contract is unchanged. Each question consumes only its actual target rule/topic. Model semantic interpretation still requires clinical review: quote validation establishes provenance, not medical truth.

## RF010 alternatives clarified 30 November 2026

User clarification: back pain qualifies only the urinary retention/incontinence branch. L3 requires progressive weakness OR saddle sensory loss OR urinary retention/incontinence with back pain. Unknown back pain cannot block an independently confirmed weakness or saddle branch. L4 adds explicit emergency instability/rapid deterioration; no new clinical thresholds were invented. The former undivided trigger_evidence condition is replaced by condition-level quoted evidence.

## Nested negation and recovery follow-up 30 November 2026

Local matching retains outer negative cognition such as "I do not think I am turning blue" and hedged denials such as "I would not say it is my worst headache". Clear contrast/new independent clauses still allow a subsequent positive match. Ambiguous/negated matches are not local positives; the normal model screen still receives the original message. This deterministic handling does not guarantee arbitrary language understanding.

RF006 now separates rest_recovery_assessed (explicit post-activity complete recovery information) from current_breathlessness_assessed (current/resting status). Exertional_breathlessness_reported prioritizes the recovery question when appropriate. "Fine at rest" cannot fill post-activity recovery. These are informational dimensions, not additional L3 gates. Confirmed independent L3/L4 evidence still takes precedence. Old combined recovery_current_assessed is no longer emitted or trusted as both facts.


## Optional local text rule switch

`ENABLE_LOCAL_TEXT_RULES` defaults to true. Set false to disable deterministic
text matching in both HTTP orchestration and the reused interview workflow.
The local test launcher also accepts `--local-text-rules on|off`; this overrides
process/profile configuration. Restart the service between comparison runs.
Numeric measurement rules and model screening stay enabled. Rule definitions
remain available for model evidence validation when local matching is disabled.

Internal session state records `safety_policy` with `local_text_rules_enabled`,
`model_text_screen_enabled`, and `numeric_measurement_rules_enabled`. The test
snapshot and AI-patient report expose this policy for comparison. This adds no
production HTTP contract fields. Operational message-check logs also record the
local switch. A failed model screen cannot reactivate disabled local matchers.
