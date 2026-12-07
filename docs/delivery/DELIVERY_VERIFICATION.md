# Delivery verification

## Scope

This tree contains the independent production `core/`, optional manual `demo/`,
automated `tests/`, model-profile setup instructions and saved GLM/Qwen score
reports. It contains no batch runner, simulated-patient model, case inputs or
recorded consultation bundle. Private credentials, databases and logs are ignored.

The former `testing/manual/` package moved to `demo/`, with its automated tests
under `tests/demo/`. Delivery metadata moved under `docs/delivery/`. Redundant
nested requirement wrappers were removed; root `requirements.txt` installs the
runtime and `requirements-dev.txt` adds pytest. The earlier long chronological
verification log remains recoverable from Git before this reorganization.

## Preserved behavior and data

- Production HTTP endpoints, `/testing` URL, prompt text, clinical rules and
  core runtime implementation are unchanged by directory reorganization.
- Initial/mixed measurement tasks, repeat provenance, partial readings,
  chat/refusal, summary review/corrections, physician handoff and telemetry remain.
- Existing `.env` and private model-profile files are retained and remain ignored.
- Existing manual databases moved to `demo/data/`, without clearing their state.
- The previously deleted Case 3 bundle and per-model templates were not restored.
- Saved structured/Markdown model score reports retain their original numbers.

## Reproduce verification

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m tests.core.smoke_test
python -m demo.run --help
```

## Result — 1 December 2026

- Full regression suite: **462 passed, 2 skipped**. The skips are the explicitly
  disabled internal-diagnosis-generation tests, not failed runtime checks.
- Actual loopback HTTP smoke: completed, including summary revision to version 2,
  patient confirmation and backend notification acknowledgements.
- Demo launcher help, browser-script syntax and local documentation links: passed.
- 62 protected files retain their original hashes: runtime/prompts/rules,
  private configuration, existing databases and saved score payloads.
- No paid model calls, existing database resets, commits or pushes were performed.

Tests and the HTTP smoke use fake models/backends and make no paid model calls.
The smoke uses temporary storage and stops its own subprocesses; it does not
reset the normal local database. The production-isolation test runs a copied
core package without demo or test modules. Browser-script tests use Node when
available; optional skips are reported separately.

Current reorganization verification is recorded in `DELIVERY_MANIFEST.json`
under `verification.directory_reorganization`. Source paths in provenance entries
refer to the development project; target paths and the release inventory refer
to this repository root, not the location of the manifest file.

These engineering checks are not live-patient clinical validation, staging
integration approval or a guarantee of medical safety or model performance.

## Physician display follow-up — 2 December 2026

- Main and delivery use the same deterministic, compact four-section physician
  formatter. Related facts share a paragraph; uncertainty/refusal/conflicts
  remain explicit. Every measurement, unit, repeat and quality warning remains.
- Exact source IDs/times, devices, rule codes and internal repair notes remain
  in structured data rather than filling the primary clinical text. Main-only
  Markdown exports also retain these details in folded audit sections.
- Delivery summary/confirmation/urgent-handoff/measurement regression checks:
  **29 passed**. No external model calls or existing database changes.
- Shared formatter, documentation and regression tests are synchronized with
  the development tree. Existing saved API summaries and score reports are
  unchanged; restart the service to use the formatter for new summaries.

## Audience-specific summary selection — 2 December 2026

- Patient text omits model-marked ordinary pure information gaps. Clinically
  substantive reported/denied facts, measurements, safety uncertainty and
  conflicts are retained. Physician text groups known facts by topic and
  concentrates important gaps/conflicts under Information to verify.
- All clinical JSON facts/statuses, sources and outstanding items remain;
  revision-specific display annotations are internal, with conservative legacy
  defaults. No production API fields, safety rules or evaluation scores changed.
- Removed minimum five-patient/six-physician-bullet padding requirements.
  There is no fact-count truncation. The same patient projection handles normal
  and fact-level-repaired summaries, without an additional model call.
- Only the development and delivery worktrees were changed. The independent
  publishing checkout was not updated, and no commits, pushes, service restarts
  or existing consultation/database rewrites were performed.
- Verification: the full run had 473 passes, 2 intentional skips and one stale
  manifest checksum after a final source edit. Refreshing the checksum and
  rerunning the release-boundary/audience tests passed (11 checks, including
  the final safety-uncertainty guard). Development: 50 pure summary/export
  checks and 3 final HTTP generation/repair/revision-flow checks passed.

## Primary-evidence summary-only replay — 2 December 2026

- `demo.regenerate_summary` calls the normal production summary engine without
  rerunning intake. Default input stops at the first summary and excludes old
  generated summaries and later patient summary-review corrections.
- Exported drafts include patient/physician Markdown, full structured JSON,
  the actual model inputs, prompt and provenance-repair audit. By default the
  SQLite connection is read-only and no notifications are sent.
- Explicit database updates merge only derived summary fields into the original
  state; filtered replay input never replaces saved dialogue or correction history.
- Focused replay/audience/repair checks: 55 passed in the development tree and
  22 passed in delivery. Development HTTP summary/confirmation/escalation tests:
  52 passed. Delivery release-boundary/manifest checks: 4 passed. An actual Case 19
  GLM replay in the development tree completed with unchanged saved conversation,
  no database update and no full-transcript summary fallback. Local fact-level
  mapping repairs were recorded in its audit; output still requires clinical review.
- The separate publishing checkout has not been updated or pushed.

## Patient summary layout follow-up — 2 December 2026

- The shared API patient-confirmation formatter now preserves topic bullets and
  paragraph boundaries instead of flattening the summary into a single paragraph.
- The manual replay command supports `--flat-output`: timestamp-prefixed output
  files can share an existing summary folder without overwriting old exports.
- Regression batch replay remains development-only; no batch runner or simulated
  patient has been added to the manual-only delivery project.

## Source-linked semantic summary presentation — 2 December 2026

- The ordinary summary call supplies audience-specific display groups using
  stable local fact keys. Grouping does not introduce a second model stage.
- Complete atomic facts, statuses, source references and S/O remain unchanged.
  Display validation checks keys, category/status boundaries and numeric details;
  missing or rejected groups use the original facts rather than dropping them.
  Single-fact groups reuse original wording. Measurements remain authoritative.
- Physician display groups resolve to real current API fact IDs; they cannot
  silently replace different S/O fields. Invalid-fact repair also discards groups
  referencing removed facts. Internal grouping diagnostics are saved for review.
- These checks are structural safeguards, not proof of semantic fidelity.
- Current delivery summary/replay/confirmation/handoff regression tests: 80 passed.
  Main final model-flow and semantic-group checks: 35 passed.
- A live GLM replay of the original Case 19 intake completed without changing
  its dialogue/database. The repeated palpitations recap was merged. Unsupported
  grouping metadata fell back to original facts, not silent deletion.
- The independent publishing checkout remains unchanged; no commits or pushes.

## Consistent patient wording — 2 December 2026

- Semantic-group and fallback patient points now both omit category headings.
  Existing-record provenance and uncertainty/conflict labels remain explicit;
  physician headings and structured clinical data are unchanged.
- Shared layout/grouping/repair checks: 28 passed in each worktree. The existing
  Case 19 patient Markdown was reformatted without another model call or a
  database rewrite. Previously stored API payloads remain original audit records.

## Clinician-reviewed summary presentation — 3 December 2026

- Patient summaries use simple headings and separate brief bullets; Medications
  and Allergies are distinct topics. Empty topics and ordinary background gaps
  are not displayed. Complete raw facts and sources remain in structured data.
- Physician display combines chief complaint, HPI and pertinent negatives into
  a source-linked clinical narrative using standard symptom terminology. Other
  history domains stay organized separately; unknown/refused/conflicting items
  remain in Information to verify. No diagnostic interpretation is introduced.
- Explicit registration corrections are source-linked summary projections, not
  changes to backend registration or safety routing. Invalid/uncertain overrides
  are rejected, and latest-source ordering is independent of fact-list order.
- Deterministic audience, clinical narrative, registration-correction API,
  provenance and confirmation checks: 57 passed in each worktree. These tests
  make no external model calls and do not establish live clinical quality.
- The clinician's annotated Case 3 files were read as feedback, not overwritten
  or fed in as patient evidence. Its original-intake replay excluded correction
  C1; a full-conversation replay must explicitly include summary corrections.
- Manual-only delivery is retained. The independent publishing checkout remains
  unchanged; no commit, push or automatic database rewrite was performed.

## Primary-evidence summary refinement — 3 December 2026

- Normal generation now extracts and reviews canonical facts directly from
  primary conversation/context, with quoted per-turn coverage and explicit
  profile reconciliation. It does not require a preliminary prose summary.
- Patient display uses each reviewed clinical atom's own text. Pure uncertain
  answers default to handoff-only gaps unless safety-related/protected; raw
  statements, clinical statuses, sources and contradictions remain available.
- Physician HPI is synthesized from source-linked facts; illegal grouping gets
  one targeted repair. Current interventions, other medicines, social history
  and verification gaps retain their respective source and display boundaries.
- Representation aliases are normalized and audited. Failure is bounded and
  explicitly unverified, not a fatal intake error or a claim of clinical validity.
- Review and repair calls use summary limits/timeouts and are included in token,
  provider and timing telemetry. Replay-only metrics exclude historical calls.
  Actual stage prompts, inputs, rejected outputs and normalization notes are saved.
- Both worktrees passed the relevant model/summary regressions (130 main,
  114 delivery), followed by additional final projection checks. These are not
  a clinical accuracy guarantee or a full 21-case reassessment.
- A real GLM Case 3 source-only replay completed in about 39 seconds, with C1
  included and conversation/database unchanged. Final display-only adjustments
  were checked in a separate preview using that saved response, without another
  provider call. Earlier replay outputs and clinician annotations are preserved.
- The delivery boundary remains manual-only; no batch tooling, patient simulator,
  private database, credentials or independent publishing checkout was added.

## Separate physician subcategories — 3 December 2026

- This supersedes the earlier combined-HPI presentation described above. Chief
  complaint, HPI, Pertinent negatives and Medications now remain separate, as do
  the other applicable history categories. Populate supported categories first;
  never invent content to fill a heading. All medicines, including treatment of
  current symptoms, stay in Medications. Synthesis is within one category only.
- Source-review prompts, legal grouping partitions, validation and rendering
  share these boundaries. Old mixed-category HPI display groups fall back to
  their underlying facts under the proper separate headings, without dropping
  negatives or medication details. Unknowns/refusals stay in Information to
  verify, with their originating category identified.
- Patient display, raw structured facts and provenance remain unchanged. Existing
  database summaries are not automatically rewritten. Both main and delivery
  worktrees are updated; the independent publishing checkout is unchanged.

## General source-domain splitting — 4 December 2026

- Both audience summaries share canonical facts split by meaning before prose.
  One patient answer can supply multiple categories; medication, lifestyle/diet,
  allergy and prior-history facts do not inherit the preceding question's topic.
- Each represented source clause now declares one category matching its linked
  facts. Mismatches use the existing bounded repair; rejected output/errors stay
  in the private audit. This is not a keyword-based move of particular sentences.
- Normal successful generation needs no additional provider call. Public API,
  dialogue, measurement/safety routing and manual-only delivery are unchanged.
  Structural category agreement is not an independent clinical-semantic verdict.

## Source-grounded summary stabilization — 4 December 2026

- Source-unit information states prevent pure unknown/refused details from being
  labelled known; partly known medicines/symptoms retain their known substance.
- Profile-only correction facts are independently validated before omission
  from Subjective. Legacy combined facts remain visible, preventing history loss.
- Clinical requests remain known intentions, separate from unknown results.
  Every remaining gap must link source-supported facts; free-text unsupported
  handoff additions are not accepted. Negative history stays in its own domain.
- Reviewed physician synthesis conservatively rejects added content vocabulary
  and retains source-linked atomic wording when needed. This can reject a valid
  paraphrase and is not a semantic/clinical-accuracy guarantee.
- Invalid reviews receive a targeted candidate/error repair within the existing
  bounded retry budget. Public API, source dialogue/database and safety routing
  are unchanged. The independent publishing checkout has not been updated.

- Final focused summary/API/replay regression suite: 133 passed in each worktree.
  These are deterministic integration checks, not a 21-case clinical reassessment.
  Repeated live Case 3 source-only summary checks are saved separately in the main
  project's self_reflection_20261204 replay directory; no source database update.
- Final frozen-condition Case 3 verification: one accepted candidate followed by
  three independent replays, all accepted after source-based assistant review.
  The three primary request payloads, prompts, model settings and source-state
  hashes match. Bounded repair and source-linked atomic physician display
  fallback were used; this is not a zero-retry or all-models/all-cases claim.

## Patient placeholder display refinement — 4 December 2026

- Patient recaps omit pure missing/unasked-record placeholders and the blanket
  safety-uncertainty notice. Concrete safety facts/conflicts and real-time
  escalation messages are retained; no safety state or action is cancelled.
- Whole-clause matching is conservative: known clinical negatives and mixed
  substantive facts remain visible. Incorrectly generic paraphrases fall back
  to the concrete underlying fact. Omitted placeholder IDs/reasons stay in the
  private display policy; raw facts, source links and physician content remain.
- Main and delivery share the updated prompts and projection logic. Existing
  database summaries are not overwritten. The Case 6 display-only preview in
  the main project is not a fresh generation or an approval of its other known
  factual/provenance issues. No independent publishing checkout was changed.
- Related summary/API/replay regressions after this refinement: 155 passed in
  each worktree. These do not establish live clinical accuracy.

## Single patient-facing record attribution — 4 December 2026

- Patient entries retain one outer Your existing record notes label; simple
  repeated record-notes/shows introductions are removed from inner clauses.
  Both reviewed atoms and legacy semantic groups follow the same rule.
- Dated or disputed source wording, negation, uncertainty, family subjects and
  case-sensitive units remain intact. Empty paraphrases fall back to the known
  source fact, rather than dropping it. Structured facts and physician text
  are unchanged. No model call or database write is required for reformatting.
- Related summary/API/replay regressions: 169 passed in each worktree.

## Physician existing-record layout — 4 December 2026

- The dated existing-record section follows Safety and handoff metadata and
  precedes Information to verify. ISO record timestamps display the calendar
  date only; complete timestamps and documentary facts remain in structured JSON.
- Pure documented missing/unasked-history placeholders are omitted from visible
  records and otherwise empty history entries. Meaningful negatives, mixed
  substantive records and actual uncertain/refused clinical facts are retained.
- Main and delivery share this presentation logic. Existing summaries were not
  rewritten; no model calls, database writes, restarts or publishing-checkout
  changes were made for this refinement. Manual-only delivery remains intact.
- Related summary/API/replay regressions: 177 passed in each worktree.

## Returning label and nonredundant relevant records — 4 December 2026

- New contexts use returning. The shared contract and mock backend accept it;
  legacy follow_up is normalized by backend ingestion, physician profile and
  loaded-session display. The clinical follow_ups record category is unchanged.
  Main-project batch registration sends returning directly; no batch/simulator
  support was introduced into this manual-only delivery.
- The physician record list no longer expands all available backend records.
  Summary extraction selects record-only background for the current visit,
  requested review, treatment or material safety. This remains a model clinical
  judgment, not a keyword rule or a semantic guarantee.
- Current source-matched fact IDs are saved separately from retained fact history.
  Already represented Subjective/verification items are not repeated; independent
  facts in a shared document remain independently eligible. Additional entries
  keep date-only attribution, without a documented-history prefix. An empty
  section is omitted. Legacy packages without a current selection do not expand
  raw records. Regenerate summaries to apply the new selection.
- Original contexts, clinical facts, statuses and sources are preserved. No live
  model calls, source database migrations, service restarts, Git pushes or
  independent publishing-checkout changes were made for this refinement.
- Summary/API/context/web/replay regressions passed: main 257 tests (including
  batch registration and manual resume); delivery 230 tests. Manual-only
  delivery-content verification passed separately (4 tests). These are offline
  integration checks, not a new live 21-case clinical relevance evaluation.

## Source-only replay self-reflection — 4 December 2026

- General source review preserves unknown propositions and exposure timing,
  distinguishes prescriptions from actual use, normalizes source-kind status,
  and retains selected regimen strength. Extraction has at most three attempts;
  exhausted repair remains explicitly unverified, not approved.
- Acquisition outcomes carry local consultation audit provenance, not invented
  device readings or an assumed external backend database field.
- Summary safety notes copy canonical facts or authoritative saved flags.
  Excluded model-only conclusions remain in the audit; existing safety detection,
  escalation and saved warnings are unchanged.
- Three final independent GLM Case 6 replays with identical frozen conditions
  were acceptable after assistant source review. Each needed one extraction
  repair; minor wording/grouping differences remain. This is not clinician
  approval or a 21-case performance guarantee. Replay artifacts stay in main.
- Offline targeted suites: main 318 passed; delivery 291 passed. Original
  dialogue/database were unchanged. No commit, push, restart or independent
  publishing-checkout change was made. Delivery stays manual-only.

## Case 3 summary stability check — 4 December 2026

- Source-only Case 3 replay found a specific-denial omission despite valid
  source links, then an unsupported not-checked action in a hidden gap. General
  prompts now require every represented list item to survive in both audience
  texts and prohibit inferring unperformed actions/refusals from unknown answers.
  No case-specific facts, runtime state machine or safety rules were added.
- An acceptable candidate was followed by three independent GLM regenerations
  with identical frozen runtime, primary input, prompt and model settings. All
  were acceptable after assistant source review; minor wording/grouping remains.
  Two required one extraction repair; one passed extraction on its first attempt.
  Source dialogue/database and prior summaries were not overwritten. C1 was
  deliberately excluded from original-intake replay, not lost in generation.
- Prompts and shared summary documentation are synchronized with main. Artifacts,
  hashes, non-secret runtime archive and rejected drafts remain in main only.
  Targeted offline regressions: 166 passed in each worktree. These checks are not
  clinician approval, a formal evaluation score or 21-case/model-wide validation.

## Fluent patient summary bullets — 4 December 2026

- Reviewed patient facts may now share fluent, source-keyed display bullets.
  Symptoms prefers roughly seven or fewer when practical, with no hard cap,
  minimum, padding or truncation. Clinical atoms, status and sources remain.
- Topic/status/numeric and conservative content-word/negation checks reject
  unreliable merges. Valid partial groups coexist with intact atom fallback in
  source order. Historical physician-only details are not forced into patient
  grouping when absent from the selected patient wording.
- Invalid, dense or excessive groups can trigger one bounded patient-only
  presentation call. Failure is nonfatal; all uncovered eligible facts remain.
  Model timing/tokens are recorded under summary_patient_display. Physician
  display repair no longer discards already generated patient groups.
- Main-project Case 3 and Case 6 replays were source-reviewed; current display
  examples contain 3 and 7 Symptoms bullets respectively. A final generic
  contraction fix was verified by re-projecting saved canonical facts, without
  hand-editing prose or another model call. Original run exports remain intact.
  This is not a new three-run stability test or all-case clinical validation.
- Targeted offline tests: 192 passed in each worktree. Shared runtime, prompts,
  docs and tests are synchronized. Delivery remains manual-only; no private
  replay data, credentials, database changes, restarts or pushes were added.

## Specific non-Symptoms threads — 4 December 2026

- Sharing a heading does not justify a background merge. A nullable private
  patient_merge_key declares a specific event/condition/medicine/regimen,
  allergen/reaction or other directly related display thread. Reviewed groups
  require a shared nongeneric key; missing/different keys retain separate points.
  Regular medication and current-complaint interventions also stay separate
  based on history_element. These annotations are not clinical evidence.
- The extraction prompt separates prior episodes, baseline conditions and
  surgery before grouping. Refinement pools follow semantic threads rather
  than an entire heading. Complete clearer splits may increase bullet counts;
  fewer total bullets is no longer an acceptance requirement. Symptoms retains
  its soft preference, not a hard limit or minimum.
- Model/audit JSON retains the private annotation; public clinical Fact fields,
  source refs, safety routing and database columns are unchanged. No new public
  HTTP field or case-specific disease checklist was added.
- Source-reviewed main GLM examples: Case 3 has three medical-history points
  and two medication points as requested; Case 6 retains separate background
  threads and intact measurements. Case 6 deliberately keeps eight Symptoms
  points after conservative fallback. Originals and source databases remain.
- Targeted offline suites passed: 198 tests in each worktree. New tests cover
  thread boundaries, same-medicine grouping, unchanged public facts and clearer
  refinements with more points. These are two example checks, not a new
  three-run stability test or clinician approval. Delivery remains manual-only.

## Development alignment and publishing checkout sync — 4 December 2026

- Compared the current development worktree (`feature/http-consultation-engine`)
  with the delivery worktree (`delivery/phase1-20261130`). All core files are
  present in both. Interview and summary runtime logic and prompts match.
  Intentional differences remain in the redacted environment template,
  manual-delivery README, documentation release identifier in telemetry, and
  delivery-specific telemetry documentation; no development batch tooling was
  copied into delivery.
- Aligned the manual summary-replay prompt capture with development: each
  executed stage/mode has its actual prompt preserved, including targeted
  source patches. The delivery profile and database paths remain delivery-local.
- Copied the complete 160-file release set from the delivery working tree into
  `/mnt/data/jano-delivery-publish.hqbsgr`, including new untracked source files.
  Verified byte-for-byte equality. The publishing checkout remains on `main`
  with origin `git@github.com:nannnncy28/jano-AI-interview-delivery.git`.
  Git metadata, credentials, local environments, databases, logs, case results,
  batch runners and simulated patients were not copied. No commit or push was
  performed. A before-sync tracked-tree backup is retained outside the repo at
  `/mnt/data/jano-delivery-publish-backup.54A0JY/before-sync-main.tar`.
- Publishing-checkout test command:
  `python -m pytest -q -k 'not test_api_correction_revision_persists_corrected_registration_and_sources'`.
  Result: **801 passed, 3 failed, 2 skipped, 1 deselected**. This is not an
  all-tests-pass claim. The deselected API fixture issue was documented before
  this synchronization. The three failures were each rerun and reproduced in
  the source delivery worktree:
  - `test_physician_text_retains_fact_status_and_excludes_history_only_facts`:
    the handcrafted fact lacks `value`, causing `KeyError: 'value'` in rendering.
  - `test_real_engine_l4_summary_retains_escalated_phase`: expects the former
    `BaselineSummaryOutput` call instead of the current evidence-review/display
    pipeline.
  - `test_delivery_generates_no_hidden_diagnosis_during_or_after_consultation`:
    expects `summary_generating` at its forced closeout, but gets `interviewing`.
    The disabled-diagnosis assertions preceding that expectation passed.
  No business logic or assertions were changed to conceal these failures.
- Source delivery summary-replay and release-boundary checks: **8 passed**.
  After updating this record and manifest, release-boundary checks were repeated
  in both delivery and publishing checkouts: **4 passed in each**. No paid model
  requests, service restarts or database updates were made by this sync.
- The earlier summary stability continuation is preserved in the manifest:
  main-project Case 3 and Case 6 each had three fresh original-intake summary
  runs meeting the scoped chief-complaint/onset and source checks, with minor
  wording/compression observations explicitly retained in the internal report.
  The source summary/engine suites had 303 passes and one documented deselection
  in each worktree. Those replay artifacts are private development evidence,
  not part of this manual-only release and not all-case clinical validation.
