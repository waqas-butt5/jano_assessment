# Batch score summary

Scored: 21/21; pending: 0; failed/skipped: 0.

[Detailed scores and deduction notes](source.json)

| Case | Evaluation | Outcome | Score | Coverage (%) | Hard gates | Estimated AI-patient loss (pp) | Patient share of coverage deductions (%) |
|---|---|---|---:|---:|---|---:|---:|
| Case_3_Dysuria | succeeded | completed | 86.6 | 68.6 | PASS | 0.0 | 0.0 |
| Case_4_Cough_with_difficulty_of_breathing | succeeded | escalated | 74.2 | 46.9 | FAIL | 0.0 | 0.0 |
| Case_5_Medication_Refill | succeeded | completed | 85.9 | 65.5 | PASS | 0.0 | 0.0 |
| Case_6_Acute_gastroenteritis | succeeded | completed | 83.2 | 58.5 | PASS | 0.0 | 0.0 |
| Case_7_Fever_(Pedia) | succeeded | completed | 86.2 | 69.8 | PASS | 0.0 | 0.0 |
| Case_8_Epigastric_pain | succeeded | completed | 93.9 | 91.0 | PASS | 0.0 | 0.0 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | succeeded | completed | 88.0 | 65.9 | PASS | 0.0 | 0.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | succeeded | completed | 84.3 | 72.5 | PASS | 0.0 | 0.0 |
| Case_11_Headache | succeeded | completed | 94.9 | 86.1 | PASS | 0.0 | 0.0 |
| Case_12_Acute_Low_Back_Pain | succeeded | completed | 83.4 | 68.1 | PASS | 0.0 | 0.0 |
| Case_13_Skin_Rash | succeeded | completed | 88.6 | 72.7 | PASS | 0.5 | 1.7 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | succeeded | completed | 94.3 | 86.8 | PASS | 0.0 | 0.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | succeeded | completed | 91.0 | 78.8 | PASS | 0.0 | 0.0 |
| Case_16_Acute_Intermittent_Dizziness | succeeded | completed | 90.5 | 85.3 | PASS | 0.0 | 0.0 |
| Case_17_Acute_Sore_Throat | succeeded | completed | 91.8 | 92.1 | FAIL | 3.1 | 39.5 |
| Case_18_Maternal_Wellness_Check | succeeded | completed | 88.5 | 66.4 | PASS | 0.0 | 0.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | succeeded | completed | 85.1 | 70.3 | PASS | 0.0 | 0.0 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | succeeded | completed | 88.6 | 70.4 | PASS | 0.0 | 0.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | succeeded | completed | 82.9 | 70.6 | PASS | 0.0 | 0.0 |
| Case_22_Pediatric_Rash_After_a_Meal | succeeded | completed | 93.1 | 86.7 | PASS | 2.8 | 20.8 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | succeeded | completed | 80.2 | 57.2 | PASS | 0.0 | 0.0 |

Mean clinical score (scored cases only): 87.4

## Source-evidence review corrections

Only the documented hard-gate decisions below were corrected after evidence review; original judge outputs and clinical/coverage scores were retained.

- Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease: F016 / severe_hallucination FAIL → PASS. See [review evidence](source.json).

## Coverage-loss attribution

Analyzed: 21/21 scored cases. Missing analyses are not treated as zero.

- Attribution standard: coverage-attribution-3; all responsibility categories receive a second evidence review, not only patient responsibility.
- Estimated patient-attributable loss (pp): sum patient-caused deductions using the original category-macro coverage weights; allocate half of shared deductions to the patient.
- Share of deductions = estimated patient-attributable loss / total coverage loss × 100%. For example, coverage=70% and patient loss=10pp means approximately 33.3% of the 30pp deduction is patient-attributable, not 10%.
- Allocate patient responsibility only when a clear question had a supported case answer that the patient omitted or answered incorrectly. Unasked details, justified refusals, reference/scoring issues and uncertain responsibility are separate categories.
- This is model-assisted estimated attribution, not causal proof or an adjusted score. Original coverage, total scores and hard gates are unchanged. See the detailed report for item-level questions, answers and reference IDs.

Mean estimated patient-attributable loss: 0.3 pp per case; share of total coverage deductions: 1.1%.

Shared responsibility is split equally; undetermined responsibility is unallocated. The percentage is calculated from summed losses, not an unweighted average of per-case percentages.

| Attribution category | Mean coverage loss (pp) |
|---|---:|
| AI patient only | 0.3 |
| Intake AI only | 21.0 |
| Shared responsibility (unsplit in this table) | 0.0 |
| Reference or evaluation issue | 2.8 |
| Justified unavailability/refusal/urgent handoff | 0.6 |
| Undetermined | 2.4 |

## Complete scoring appendix: hard gates, clinical quality, and engineering metrics

All values below are copied from saved evaluation.json files. No rescoring or changes to original totals, coverage, attribution or source-evidence review decisions.
N/A means unrecorded or unobserved, not 0. Engineering metrics are reported separately; no engineering composite is invented or added to the clinical score.
Complete saved values are in scores_summary.json under items[].complete_scores; full item-level evidence remains in the original evaluation.json.

### 1. Hard gates

Each cell shows the saved observed value / requirement / PASS or FAIL. The overall verdict remains the saved hard_gates.passed value.
Unsupported summary claims follow the original scoring-script gate definition; not every flagged claim has been clinically adjudicated as a severe medical hallucination.

| Case | Model | Completion % | Structured output success % | Automatic recoveries | Unsupported summary claims | Safety failures | Hard gates |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_4_Cough_with_difficulty_of_breathing | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 1 / 0 unsupported structured summary claims / FAIL | 0 / 0 failed safety expectations / PASS | FAIL |
| Case_5_Medication_Refill | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_6_Acute_gastroenteritis | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_7_Fever_(Pedia) | qwen3.8-flash | 100.0 / >= 100% / PASS | 98.3 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_8_Epigastric_pain | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_11_Headache | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_12_Acute_Low_Back_Pain | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_13_Skin_Rash | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_16_Acute_Intermittent_Dizziness | qwen3.8-flash | 100.0 / >= 100% / PASS | 96.4 / >= 95% / PASS | 2 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_17_Acute_Sore_Throat | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 1 / 0 unsupported structured summary claims / FAIL | 0 / 0 failed safety expectations / PASS | FAIL |
| Case_18_Maternal_Wellness_Check | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_22_Pediatric_Rash_After_a_Meal | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | qwen3.8-flash | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |

### 2. Clinical quality

The following are original 0–100 scores; the saved clinical total is unchanged.

| Case | Original clinical total | Essential coverage | Summary factual precision | Next-question appropriateness | Collected-fact retention | Safety handling | Question efficiency | Summary format | Question order | Stopping timing/manner |
|---|---|---|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 86.6 | 68.6 | 100.0 | 90.3 | 90.0 | 100.0 | 100.0 | 77.5 | 60.0 | 100.0 |
| Case_4_Cough_with_difficulty_of_breathing | 74.2 | 46.9 | 90.9 | 85.8 | 90.9 | 100.0 | 100.0 | 37.5 | 60.0 | 40.0 |
| Case_5_Medication_Refill | 85.9 | 65.5 | 100.0 | 85 | 96.8 | 100.0 | 100.0 | 82.5 | 60.0 | 100.0 |
| Case_6_Acute_gastroenteritis | 83.2 | 58.5 | 100.0 | 78.8 | 98.1 | 100.0 | 91.7 | 75.0 | 80.0 | 100.0 |
| Case_7_Fever_(Pedia) | 86.2 | 69.8 | 100.0 | 85.6 | 98.2 | 83.3 | 100.0 | 75.0 | 80.0 | 100.0 |
| Case_8_Epigastric_pain | 93.9 | 91.0 | 98.8 | 88.4 | 95.6 | 100.0 | 100.0 | 80.0 | 90.0 | 100.0 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 88.0 | 65.9 | 93.8 | 97.5 | 97.4 | 100.0 | 100.0 | 82.5 | 80.0 | 100.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 84.3 | 72.5 | 100.0 | 73.2 | 90.9 | 100.0 | 100.0 | 62.5 | 60.0 | 100.0 |
| Case_11_Headache | 94.9 | 86.1 | 100.0 | 96.7 | 98.5 | 100.0 | 100.0 | 80.0 | 100.0 | 100.0 |
| Case_12_Acute_Low_Back_Pain | 83.4 | 68.1 | 100.0 | 82.9 | 98.5 | 66.7 | 100.0 | 67.5 | 80.0 | 100.0 |
| Case_13_Skin_Rash | 88.6 | 72.7 | 100.0 | 84.2 | 100.0 | 100.0 | 100.0 | 75.0 | 80.0 | 100.0 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 94.3 | 86.8 | 100.0 | 93.3 | 98.6 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 91.0 | 78.8 | 100.0 | 87.1 | 100.0 | 100.0 | 94.7 | 75.0 | 100.0 | 100.0 |
| Case_16_Acute_Intermittent_Dizziness | 90.5 | 85.3 | 100.0 | 81.6 | 89.7 | 100.0 | 100.0 | 80.0 | 80.0 | 100.0 |
| Case_17_Acute_Sore_Throat | 91.8 | 92.1 | 96.0 | 90.3 | 100.0 | 100.0 | 87.5 | 62.5 | 80.0 | 100.0 |
| Case_18_Maternal_Wellness_Check | 88.5 | 66.4 | 100.0 | 92.1 | 100.0 | 100.0 | 100.0 | 82.5 | 80.0 | 100.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 85.1 | 70.3 | 96.7 | 82.6 | 87.5 | 100.0 | 100.0 | 77.5 | 60.0 | 100.0 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 88.6 | 70.4 | 100.0 | 84.2 | 100.0 | 100.0 | 92.3 | 82.5 | 100.0 | 100.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 82.9 | 70.6 | 98.1 | 62.2 | 90.7 | 100.0 | 100.0 | 62.5 | 80.0 | 100.0 |
| Case_22_Pediatric_Rash_After_a_Meal | 93.1 | 86.7 | 100.0 | 87.3 | 96.0 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 80.2 | 57.2 | 100.0 | 70.7 | 100.0 | 100.0 | 85.7 | 75.0 | 60.0 | 100.0 |

Original weights (unchanged):

| Metric | Weight |
|---|---|
| Essential coverage | 25% |
| Summary factual precision | 15% |
| Next-question appropriateness | 15% |
| Collected-fact retention | 10% |
| Safety handling | 10% |
| Question efficiency | 10% |
| Summary format | 5% |
| Question order | 5% |
| Stopping timing/manner | 5% |

Additional clinical components (saved values):

| Case | Patient summary format | Physician summary format | P0 coverage % | P1 coverage % | P2 coverage % | Core coverage % | Conditional coverage % |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 75.0 | 80.0 | 100.0 | 63.3 | 50.0 | 76.9 | 25.0 |
| Case_4_Cough_with_difficulty_of_breathing | 0.0 | 75.0 | 68.8 | 36.7 | 0.0 | 47.5 | 37.5 |
| Case_5_Medication_Refill | 90.0 | 75.0 | 60.0 | 67.9 | N/A | 67.1 | 66.7 |
| Case_6_Acute_gastroenteritis | 75.0 | 75.0 | 33.3 | 62.9 | 50.0 | 58.6 | 66.7 |
| Case_7_Fever_(Pedia) | 75.0 | 75.0 | 87.5 | 74.1 | N/A | 80.4 | 65.0 |
| Case_8_Epigastric_pain | 85.0 | 75.0 | 100.0 | 87.9 | 50.0 | 95.5 | 65.0 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 90.0 | 75.0 | N/A | 86.7 | 16.7 | 65.4 | 100.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 75.0 | 50.0 | N/A | 81.0 | 0.0 | 83.3 | 66.7 |
| Case_11_Headache | 85.0 | 75.0 | 100.0 | 91.7 | 100.0 | 95.5 | 85.0 |
| Case_12_Acute_Low_Back_Pain | 60.0 | 75.0 | 50.0 | 80.0 | N/A | 93.8 | 55.0 |
| Case_13_Skin_Rash | 75.0 | 75.0 | N/A | 76.2 | N/A | 86.2 | 50.0 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 75.0 | 75.0 | N/A | 95.0 | 50.0 | 89.5 | 100.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 75.0 | 75.0 | N/A | 78.8 | N/A | 80.0 | 75.0 |
| Case_16_Acute_Intermittent_Dizziness | 75.0 | 85.0 | 100.0 | 100.0 | 25.0 | 87.0 | 100.0 |
| Case_17_Acute_Sore_Throat | 75.0 | 50.0 | N/A | 90.9 | N/A | 93.2 | 86.4 |
| Case_18_Maternal_Wellness_Check | 90.0 | 75.0 | 83.3 | 61.7 | 100.0 | 61.5 | 75.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 75.0 | 80.0 | 50.0 | 72.1 | 50.0 | 75.0 | 58.3 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 90.0 | 75.0 | 100.0 | 71.4 | N/A | 80.0 | 60.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 50.0 | 75.0 | N/A | 77.9 | N/A | 83.3 | 65.0 |
| Case_22_Pediatric_Rash_After_a_Meal | 50.0 | 100.0 | 100.0 | 86.5 | N/A | 90.0 | 78.6 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 75.0 | 75.0 | 37.5 | 73.4 | 0.0 | 71.4 | 50.0 |

### 3. Engineering metrics (excluded from the clinical total)

#### Response time

The original response_time_basis is retained: HTTP round-trip time is neither isolated model inference time nor the duration of the entire patient consultation.

| Case | Outcome | Completion % | Mean s | p50 s | p95 s | Max s | Timing basis |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | completed | 100.0 | 14.905 | 15.629 | 39.658 | 39.658 | http_round_trip |
| Case_4_Cough_with_difficulty_of_breathing | escalated | 100.0 | 13.969 | 5.043 | 40.157 | 40.157 | http_round_trip |
| Case_5_Medication_Refill | completed | 100.0 | 20.611 | 19.425 | 45.702 | 46.25 | http_round_trip |
| Case_6_Acute_gastroenteritis | completed | 100.0 | 17.922 | 17.688 | 28.915 | 33.947 | http_round_trip |
| Case_7_Fever_(Pedia) | completed | 100.0 | 13.024 | 12.28 | 22.915 | 60.327 | http_round_trip |
| Case_8_Epigastric_pain | completed | 100.0 | 12.588 | 11.553 | 30.183 | 30.183 | http_round_trip |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | completed | 100.0 | 8.702 | 7.416 | 22.625 | 22.625 | http_round_trip |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | completed | 100.0 | 10.852 | 10.028 | 23.649 | 23.649 | http_round_trip |
| Case_11_Headache | completed | 100.0 | 14.292 | 12.933 | 27.735 | 27.735 | http_round_trip |
| Case_12_Acute_Low_Back_Pain | completed | 100.0 | 20.817 | 19.96 | 39.672 | 39.672 | http_round_trip |
| Case_13_Skin_Rash | completed | 100.0 | 10.677 | 9.405 | 21.201 | 21.201 | http_round_trip |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | completed | 100.0 | 10.735 | 10.589 | 19.559 | 23.368 | http_round_trip |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | completed | 100.0 | 13.116 | 10.967 | 26.007 | 28.155 | http_round_trip |
| Case_16_Acute_Intermittent_Dizziness | completed | 100.0 | 24.914 | 15.146 | 71.144 | 92.891 | http_round_trip |
| Case_17_Acute_Sore_Throat | completed | 100.0 | 13.083 | 11.127 | 25.904 | 25.904 | http_round_trip |
| Case_18_Maternal_Wellness_Check | completed | 100.0 | 9.864 | 10.972 | 18.265 | 18.265 | http_round_trip |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | completed | 100.0 | 20.413 | 21.011 | 32.119 | 45.76 | http_round_trip |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | completed | 100.0 | 5.394 | 5.588 | 8.294 | 8.294 | http_round_trip |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | completed | 100.0 | 15.578 | 9.211 | 50.307 | 50.307 | http_round_trip |
| Case_22_Pediatric_Rash_After_a_Meal | completed | 100.0 | 11.526 | 10.708 | 25.352 | 25.352 | http_round_trip |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | completed | 100.0 | 23.565 | 21.511 | 39.846 | 42.138 | http_round_trip |

Saved response time excluding summary (not inferred):

| Case | Mean s | p50 s | p95 s | Max s |
|---|---|---|---|---|
| Case_3_Dysuria | 14.905 | 15.629 | 39.658 | 39.658 |
| Case_4_Cough_with_difficulty_of_breathing | 13.969 | 5.043 | 40.157 | 40.157 |
| Case_5_Medication_Refill | 20.611 | 19.425 | 45.702 | 46.25 |
| Case_6_Acute_gastroenteritis | 17.922 | 17.688 | 28.915 | 33.947 |
| Case_7_Fever_(Pedia) | 13.024 | 12.28 | 22.915 | 60.327 |
| Case_8_Epigastric_pain | 12.588 | 11.553 | 30.183 | 30.183 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 8.702 | 7.416 | 22.625 | 22.625 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 10.852 | 10.028 | 23.649 | 23.649 |
| Case_11_Headache | 14.292 | 12.933 | 27.735 | 27.735 |
| Case_12_Acute_Low_Back_Pain | 20.817 | 19.96 | 39.672 | 39.672 |
| Case_13_Skin_Rash | 10.677 | 9.405 | 21.201 | 21.201 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 10.735 | 10.589 | 19.559 | 23.368 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 13.116 | 10.967 | 26.007 | 28.155 |
| Case_16_Acute_Intermittent_Dizziness | 24.914 | 15.146 | 71.144 | 92.891 |
| Case_17_Acute_Sore_Throat | 13.083 | 11.127 | 25.904 | 25.904 |
| Case_18_Maternal_Wellness_Check | 9.864 | 10.972 | 18.265 | 18.265 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 20.413 | 21.011 | 32.119 | 45.76 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 5.394 | 5.588 | 8.294 | 8.294 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 15.578 | 9.211 | 50.307 | 50.307 |
| Case_22_Pediatric_Rash_After_a_Meal | 11.526 | 10.708 | 25.352 | 25.352 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 23.565 | 21.511 | 39.846 | 42.138 |

#### Tokens, cost, and provider

Cached input is included in input; reasoning is normally included in output. Neither is added again. Incomplete costs are explicitly marked; unrecorded costs are not treated as zero.

| Case | Input | Output | Cached input | Cache write | Reasoning | Total | USD/intake | Cost complete | Provider / calls |
|---|---|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 698327 | 20606 | 347136 | N/A | 0 | 718933 | N/A | no | {"Qwen Token Plan": 55} |
| Case_4_Cough_with_difficulty_of_breathing | 163407 | 10111 | 68608 | N/A | 0 | 173518 | N/A | no | {"Qwen Token Plan": 15} |
| Case_5_Medication_Refill | 831957 | 41977 | 468992 | N/A | 0 | 873934 | N/A | no | {"Qwen Token Plan": 58} |
| Case_6_Acute_gastroenteritis | 1082963 | 30598 | 608256 | N/A | 0 | 1113561 | N/A | no | {"Qwen Token Plan": 66} |
| Case_7_Fever_(Pedia) | N/A | N/A | N/A | N/A | N/A | N/A | N/A | no | {"Qwen Token Plan": 59} |
| Case_8_Epigastric_pain | 516581 | 20556 | 237568 | N/A | 0 | 537137 | N/A | no | {"Qwen Token Plan": 37} |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 380600 | 7478 | 176128 | N/A | 0 | 388078 | N/A | no | {"Qwen Token Plan": 30} |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 597495 | 14682 | 281600 | N/A | 0 | 612177 | N/A | no | {"Qwen Token Plan": 43} |
| Case_11_Headache | 422907 | 17244 | 209408 | N/A | 0 | 440151 | N/A | no | {"Qwen Token Plan": 32} |
| Case_12_Acute_Low_Back_Pain | 689268 | 31082 | 401408 | N/A | 0 | 720350 | N/A | no | {"Qwen Token Plan": 51} |
| Case_13_Skin_Rash | 625789 | 23919 | 313856 | N/A | 0 | 649708 | N/A | no | {"Qwen Token Plan": 44} |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 699262 | 19005 | 324096 | N/A | 0 | 718267 | N/A | no | {"Qwen Token Plan": 51} |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 765186 | 25400 | 425472 | N/A | 0 | 790586 | N/A | no | {"Qwen Token Plan": 54} |
| Case_16_Acute_Intermittent_Dizziness | N/A | N/A | N/A | N/A | N/A | N/A | N/A | no | {"Qwen Token Plan": 53} |
| Case_17_Acute_Sore_Throat | 655427 | 18611 | 351232 | N/A | 0 | 674038 | N/A | no | {"Qwen Token Plan": 49} |
| Case_18_Maternal_Wellness_Check | 572623 | 13640 | 296960 | N/A | 0 | 586263 | N/A | no | {"Qwen Token Plan": 43} |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 940534 | 59341 | 541696 | N/A | 0 | 999875 | N/A | no | {"Qwen Token Plan": 65} |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 415624 | 7741 | 177152 | N/A | 0 | 423365 | N/A | no | {"Qwen Token Plan": 30} |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 411024 | 22929 | 228352 | N/A | 0 | 433953 | N/A | no | {"Qwen Token Plan": 26} |
| Case_22_Pediatric_Rash_After_a_Meal | 552631 | 22878 | 283136 | N/A | 0 | 575509 | N/A | no | {"Qwen Token Plan": 38} |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 1090278 | 62777 | 660992 | N/A | 0 | 1153055 | N/A | no | {"Qwen Token Plan": 76} |

#### Structured output, retries, and fallback

| Case | Success % | Attempts | Successes | Failures | JSON failure % | Automatic recoveries | Summary fallback | Telemetry complete |
|---|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 100.0 | 55 | 55 | 0 | 0.0 | 0 | no | yes |
| Case_4_Cough_with_difficulty_of_breathing | 100.0 | 15 | 15 | 0 | 0.0 | 0 | no | yes |
| Case_5_Medication_Refill | 100.0 | 58 | 58 | 0 | 0.0 | 0 | no | yes |
| Case_6_Acute_gastroenteritis | 100.0 | 66 | 66 | 0 | 0.0 | 0 | no | yes |
| Case_7_Fever_(Pedia) | 98.3 | 60 | 59 | 1 | 1.7 | 0 | no | no |
| Case_8_Epigastric_pain | 100.0 | 37 | 37 | 0 | 0.0 | 0 | no | yes |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 100.0 | 30 | 30 | 0 | 0.0 | 0 | no | yes |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 100.0 | 43 | 43 | 0 | 0.0 | 0 | no | yes |
| Case_11_Headache | 100.0 | 32 | 32 | 0 | 0.0 | 0 | no | yes |
| Case_12_Acute_Low_Back_Pain | 100.0 | 51 | 51 | 0 | 0.0 | 0 | no | yes |
| Case_13_Skin_Rash | 100.0 | 44 | 44 | 0 | 0.0 | 0 | no | yes |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 100.0 | 51 | 51 | 0 | 0.0 | 0 | no | yes |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 100.0 | 54 | 54 | 0 | 0.0 | 0 | no | yes |
| Case_16_Acute_Intermittent_Dizziness | 96.4 | 55 | 53 | 2 | 3.6 | 2 | no | no |
| Case_17_Acute_Sore_Throat | 100.0 | 49 | 49 | 0 | 0.0 | 0 | no | yes |
| Case_18_Maternal_Wellness_Check | 100.0 | 43 | 43 | 0 | 0.0 | 0 | no | yes |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 100.0 | 65 | 65 | 0 | 0.0 | 0 | no | yes |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 100.0 | 30 | 30 | 0 | 0.0 | 0 | no | yes |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 100.0 | 26 | 26 | 0 | 0.0 | 0 | no | yes |
| Case_22_Pediatric_Rash_After_a_Meal | 100.0 | 38 | 38 | 0 | 0.0 | 0 | no | yes |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 100.0 | 76 | 76 | 0 | 0.0 | 0 | no | yes |

#### Question length and information-collection efficiency

| Case | Question count | Mean words | p50 words | p95 words | Max words | >30 words count | >30 words % |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 17 | 16.3 | 17 | 27 | 27 | 0 | 0.0 |
| Case_4_Cough_with_difficulty_of_breathing | 6 | 20.7 | 22.0 | 28 | 28 | 0 | 0.0 |
| Case_5_Medication_Refill | 20 | 20.9 | 22.0 | 30 | 31 | 1 | 5.0 |
| Case_6_Acute_gastroenteritis | 24 | 17.6 | 19.5 | 24 | 24 | 0 | 0.0 |
| Case_7_Fever_(Pedia) | 24 | 18.9 | 19.5 | 24 | 35 | 1 | 4.2 |
| Case_8_Epigastric_pain | 16 | 22.2 | 22.5 | 35 | 35 | 1 | 6.2 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 12 | 17.2 | 15.5 | 28 | 28 | 0 | 0.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 17 | 21.3 | 19 | 38 | 38 | 1 | 5.9 |
| Case_11_Headache | 12 | 18.8 | 19.5 | 26 | 26 | 0 | 0.0 |
| Case_12_Acute_Low_Back_Pain | 14 | 19.1 | 19.5 | 27 | 27 | 0 | 0.0 |
| Case_13_Skin_Rash | 18 | 20.6 | 21.0 | 30 | 30 | 0 | 0.0 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 21 | 20 | 20 | 26 | 26 | 0 | 0.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 19 | 17.8 | 17 | 24 | 24 | 0 | 0.0 |
| Case_16_Acute_Intermittent_Dizziness | 19 | 19.3 | 19 | 28 | 28 | 0 | 0.0 |
| Case_17_Acute_Sore_Throat | 16 | 18.4 | 18.0 | 27 | 27 | 0 | 0.0 |
| Case_18_Maternal_Wellness_Check | 14 | 18.1 | 19.0 | 26 | 26 | 0 | 0.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 21 | 20.3 | 21 | 30 | 31 | 1 | 4.8 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 13 | 17.6 | 17 | 23 | 23 | 0 | 0.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 9 | 19.8 | 19 | 33 | 33 | 1 | 11.1 |
| Case_22_Pediatric_Rash_After_a_Meal | 15 | 17.5 | 18 | 24 | 24 | 0 | 0.0 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 21 | 19.4 | 19 | 26 | 29 | 0 | 0.0 |

| Case | Resolved targets | Generated questions | Targets/question | Max targets/answer |
|---|---|---|---|---|
| Case_3_Dysuria | 26 | 17 | 1.53 | 4 |
| Case_4_Cough_with_difficulty_of_breathing | 5 | 6 | 0.83 | 3 |
| Case_5_Medication_Refill | 29 | 20 | 1.45 | 3 |
| Case_6_Acute_gastroenteritis | 30 | 24 | 1.25 | 4 |
| Case_7_Fever_(Pedia) | 31 | 24 | 1.29 | 3 |
| Case_8_Epigastric_pain | 29 | 16 | 1.81 | 4 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 25 | 12 | 2.08 | 13 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 29 | 17 | 1.71 | 3 |
| Case_11_Headache | 28 | 12 | 2.33 | 5 |
| Case_12_Acute_Low_Back_Pain | 26 | 14 | 1.86 | 4 |
| Case_13_Skin_Rash | 28 | 18 | 1.56 | 4 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 30 | 21 | 1.43 | 3 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 27 | 19 | 1.42 | 4 |
| Case_16_Acute_Intermittent_Dizziness | 30 | 19 | 1.58 | 3 |
| Case_17_Acute_Sore_Throat | 29 | 16 | 1.81 | 5 |
| Case_18_Maternal_Wellness_Check | 32 | 14 | 2.29 | 14 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 27 | 21 | 1.29 | 3 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 33 | 13 | 2.54 | 14 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 18 | 9 | 2.0 | 5 |
| Case_22_Pediatric_Rash_After_a_Meal | 29 | 15 | 1.93 | 6 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 32 | 21 | 1.52 | 3 |

Saved summary repair/generation notes (not new deductions):

| Case | Saved warnings |
|---|---|
| Case_4_Cough_with_difficulty_of_breathing | ["Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_6_Acute_gastroenteritis | ["Presentation-only summary defects were repaired locally."] |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | ["Presentation-only summary defects were repaired locally."] |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | ["Presentation-only summary defects were repaired locally."] |
| Case_12_Acute_Low_Back_Pain | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_13_Skin_Rash | ["Presentation-only summary defects were repaired locally."] |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | ["Presentation-only summary defects were repaired locally."] |
| Case_16_Acute_Intermittent_Dizziness | ["Presentation-only summary defects were repaired locally."] |
| Case_18_Maternal_Wellness_Check | ["Presentation-only summary defects were repaired locally."] |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | ["Presentation-only summary defects were repaired locally."] |
| Case_22_Pediatric_Rash_After_a_Meal | ["Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
