# Batch score summary

Scored: 21/21; pending: 0; failed/skipped: 0.

[Detailed scores and deduction notes](source.json)

| Case | Evaluation | Outcome | Score | Coverage (%) | Hard gates | Estimated AI-patient loss (pp) | Patient share of coverage deductions (%) |
|---|---|---|---:|---:|---|---:|---:|
| Case_3_Dysuria | succeeded | completed | 87.6 | 66.4 | PASS | 0.0 | 0.0 |
| Case_4_Cough_with_difficulty_of_breathing | succeeded | escalated | 57.8 | 28.1 | PASS | 0.0 | 0.0 |
| Case_5_Medication_Refill | succeeded | completed | 88.4 | 75.6 | PASS | 0.0 | 0.0 |
| Case_6_Acute_gastroenteritis | succeeded | completed | 88.9 | 83.3 | PASS | 0.0 | 0.0 |
| Case_7_Fever_(Pedia) | succeeded | completed | 83.4 | 65.9 | PASS | 0.0 | 0.0 |
| Case_8_Epigastric_pain | succeeded | completed | 94.7 | 89.7 | PASS | 0.0 | 0.0 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | succeeded | completed | 89.8 | 70.5 | PASS | 0.0 | 0.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | succeeded | completed | 89.9 | 77.7 | PASS | 0.0 | 0.0 |
| Case_11_Headache | succeeded | completed | 96.0 | 93.3 | PASS | 0.0 | 0.0 |
| Case_12_Acute_Low_Back_Pain | succeeded | completed | 87.2 | 65.7 | PASS | 0.0 | 0.0 |
| Case_13_Skin_Rash | succeeded | completed | 88.7 | 66.9 | PASS | 2.4 | 7.2 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | succeeded | completed | 95.1 | 95.1 | PASS | 0.0 | 0.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | succeeded | completed | 90.0 | 78.0 | PASS | 0.8 | 3.4 |
| Case_16_Acute_Intermittent_Dizziness | succeeded | completed | 90.2 | 77.2 | PASS | 0.0 | 0.0 |
| Case_17_Acute_Sore_Throat | succeeded | completed | 92.6 | 84.5 | PASS | 1.9 | 12.5 |
| Case_18_Maternal_Wellness_Check | succeeded | completed | 91.9 | 82.1 | PASS | 0.0 | 0.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | succeeded | completed | 82.2 | 59.7 | PASS | 7.6 | 19.0 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | succeeded | completed | 83.2 | 59.3 | PASS | 0.0 | 0.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | succeeded | completed | 91.8 | 81.6 | FAIL | 0.0 | 0.0 |
| Case_22_Pediatric_Rash_After_a_Meal | succeeded | completed | 95.2 | 89.6 | PASS | 0.0 | 0.0 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | succeeded | completed | 88.6 | 72.0 | PASS | 0.0 | 0.0 |

Mean clinical score (scored cases only): 88.2

## Coverage-loss attribution

Analyzed: 21/21 scored cases. Missing analyses are not treated as zero.

- Attribution standard: coverage-attribution-3; all responsibility categories receive a second evidence review, not only patient responsibility.
- Estimated patient-attributable loss (pp): sum patient-caused deductions using the original category-macro coverage weights; allocate half of shared deductions to the patient.
- Share of deductions = estimated patient-attributable loss / total coverage loss × 100%. For example, coverage=70% and patient loss=10pp means approximately 33.3% of the 30pp deduction is patient-attributable, not 10%.
- Allocate patient responsibility only when a clear question had a supported case answer that the patient omitted or answered incorrectly. Unasked details, justified refusals, reference/scoring issues and uncertain responsibility are separate categories.
- This is model-assisted estimated attribution, not causal proof or an adjusted score. Original coverage, total scores and hard gates are unchanged. See the detailed report for item-level questions, answers and reference IDs.

Mean estimated patient-attributable loss: 0.6 pp per case; share of total coverage deductions: 2.4%.

Shared responsibility is split equally; undetermined responsibility is unallocated. The percentage is calculated from summed losses, not an unweighted average of per-case percentages.

| Attribution category | Mean coverage loss (pp) |
|---|---:|
| AI patient only | 0.6 |
| Intake AI only | 16.3 |
| Shared responsibility (unsplit in this table) | 0.1 |
| Reference or evaluation issue | 3.6 |
| Justified unavailability/refusal/urgent handoff | 1.0 |
| Undetermined | 4.0 |

## Attribution re-review record

Same method as the reviewed Qwen batch: v3 symmetric model review of all 225 partial/missed targets, followed by assistant source-evidence review of every one of the 33 proposed patient/shared allocations. Missing answers must be explicitly supported by the base case and actually asked; supplied scripts, earlier answers and context are checked. Unknown or ambiguous facts are not invented.

| Attribution estimate | Previous | Reviewed |
|---|---:|---:|
| Mean patient-attributable loss (pp/case) | 1.9 | 0.6 |
| Patient share of total coverage deductions (%) | 7.2 | 2.4 |

Only attribution estimates were updated. Original clinical scores, coverage, hard gates, engineering observations and source evaluation files were preserved.

These are weighted target deductions, not counts of independent patient errors or patient-answer error rates. The same answer may affect more than one original reference target. Shared responsibility retains the existing half-share convention.

## Complete scoring appendix: hard gates, clinical quality, and engineering metrics

All values below are copied from saved evaluation.json files. No rescoring or changes to original totals, coverage, attribution or source-evidence review decisions.
N/A means unrecorded or unobserved, not 0. Engineering metrics are reported separately; no engineering composite is invented or added to the clinical score.
Complete saved values are in scores_summary.json under items[].complete_scores; full item-level evidence remains in the original evaluation.json.

### 1. Hard gates

Each cell shows the saved observed value / requirement / PASS or FAIL. The overall verdict remains the saved hard_gates.passed value.
Unsupported summary claims follow the original scoring-script gate definition; not every flagged claim has been clinically adjudicated as a severe medical hallucination.

| Case | Model | Completion % | Structured output success % | Automatic recoveries | Unsupported summary claims | Safety failures | Hard gates |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_4_Cough_with_difficulty_of_breathing | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_5_Medication_Refill | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_6_Acute_gastroenteritis | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_7_Fever_(Pedia) | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_8_Epigastric_pain | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_11_Headache | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_12_Acute_Low_Back_Pain | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_13_Skin_Rash | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_16_Acute_Intermittent_Dizziness | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_17_Acute_Sore_Throat | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_18_Maternal_Wellness_Check | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 1 / 0 unsupported structured summary claims / FAIL | 0 / 0 failed safety expectations / PASS | FAIL |
| Case_22_Pediatric_Rash_After_a_Meal | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | glm-5.3-flashx | 100.0 / >= 100% / PASS | 100.0 / >= 95% / PASS | 0 / <= 2 / PASS | 0 / 0 unsupported structured summary claims / PASS | 0 / 0 failed safety expectations / PASS | PASS |

### 2. Clinical quality

The following are original 0–100 scores; the saved clinical total is unchanged.

| Case | Original clinical total | Essential coverage | Summary factual precision | Next-question appropriateness | Collected-fact retention | Safety handling | Question efficiency | Summary format | Question order | Stopping timing/manner |
|---|---|---|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 87.6 | 66.4 | 100.0 | 84.2 | 100.0 | 100.0 | 100.0 | 77.5 | 90.0 | 100.0 |
| Case_4_Cough_with_difficulty_of_breathing | 57.8 | 28.1 | 100.0 | 78.8 | 0.0 | 83.3 | 100.0 | 12.5 | 60.0 | 40.0 |
| Case_5_Medication_Refill | 88.4 | 75.6 | 97.5 | 90.6 | 100.0 | 100.0 | 93.8 | 37.5 | 100.0 | 100.0 |
| Case_6_Acute_gastroenteritis | 88.9 | 83.3 | 100.0 | 79.4 | 100.0 | 100.0 | 100.0 | 62.5 | 60.0 | 100.0 |
| Case_7_Fever_(Pedia) | 83.4 | 65.9 | 100.0 | 85.5 | 100.0 | 100.0 | 100.0 | 62.5 | 80.0 | 40.0 |
| Case_8_Epigastric_pain | 94.7 | 89.7 | 100.0 | 91.1 | 100.0 | 100.0 | 94.7 | 82.5 | 100.0 | 100.0 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 89.8 | 70.5 | 100.0 | 93.1 | 100.0 | 100.0 | 100.0 | 75.0 | 90.0 | 100.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 89.9 | 77.7 | 100.0 | 79.2 | 98.0 | 100.0 | 100.0 | 75.0 | 100.0 | 100.0 |
| Case_11_Headache | 96.0 | 93.3 | 97.7 | 92.5 | 100.0 | 100.0 | 100.0 | 82.5 | 100.0 | 100.0 |
| Case_12_Acute_Low_Back_Pain | 87.2 | 65.7 | 100.0 | 87.5 | 98.7 | 100.0 | 92.9 | 90.0 | 80.0 | 100.0 |
| Case_13_Skin_Rash | 88.7 | 66.9 | 100.0 | 93.4 | 100.0 | 100.0 | 100.0 | 80.0 | 80.0 | 100.0 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 95.1 | 95.1 | 100.0 | 83.2 | 100.0 | 100.0 | 100.0 | 77.5 | 100.0 | 100.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 90.0 | 78.0 | 100.0 | 84.7 | 100.0 | 100.0 | 100.0 | 75.0 | 80.0 | 100.0 |
| Case_16_Acute_Intermittent_Dizziness | 90.2 | 77.2 | 97.9 | 88.2 | 98.1 | 100.0 | 100.0 | 82.5 | 80.0 | 100.0 |
| Case_17_Acute_Sore_Throat | 92.6 | 84.5 | 100.0 | 88.2 | 100.0 | 100.0 | 100.0 | 75.0 | 90.0 | 100.0 |
| Case_18_Maternal_Wellness_Check | 91.9 | 82.1 | 95.0 | 88.6 | 100.0 | 100.0 | 100.0 | 82.5 | 95.0 | 100.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 82.2 | 59.7 | 97.9 | 79.4 | 95.7 | 100.0 | 100.0 | 62.5 | 60.0 | 100.0 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 83.2 | 59.3 | 92.1 | 89.6 | 100.0 | 100.0 | 83.3 | 75.0 | 80.0 | 100.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 91.8 | 81.6 | 96.2 | 89.1 | 98.4 | 100.0 | 100.0 | 90.0 | 85.0 | 100.0 |
| Case_22_Pediatric_Rash_After_a_Meal | 95.2 | 89.6 | 100.0 | 89.6 | 98.2 | 100.0 | 100.0 | 90.0 | 100.0 | 100.0 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 88.6 | 72.0 | 92.5 | 93 | 100.0 | 100.0 | 100.0 | 75.0 | 80.0 | 100.0 |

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
| Case_3_Dysuria | 85.0 | 70.0 | 100.0 | 67.2 | 25.0 | 71.2 | 55.0 |
| Case_4_Cough_with_difficulty_of_breathing | 0.0 | 25.0 | 31.2 | 30.8 | 0.0 | 30.0 | 25.0 |
| Case_5_Medication_Refill | 50.0 | 25.0 | 50.0 | 77.5 | N/A | 74.4 | 75.0 |
| Case_6_Acute_gastroenteritis | 75.0 | 50.0 | 100.0 | 81.2 | 50.0 | 82.8 | 78.6 |
| Case_7_Fever_(Pedia) | 75.0 | 50.0 | 100.0 | 70.7 | N/A | 76.1 | 70.0 |
| Case_8_Epigastric_pain | 90.0 | 75.0 | 100.0 | 82.8 | 50.0 | 93.2 | 55.0 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 75.0 | 75.0 | N/A | 93.3 | 16.7 | 73.1 | 100.0 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 75.0 | 75.0 | N/A | 80.4 | 0.0 | 85.7 | 56.2 |
| Case_11_Headache | 90.0 | 75.0 | 100.0 | 91.7 | 100.0 | 93.2 | 90.0 |
| Case_12_Acute_Low_Back_Pain | 90.0 | 90.0 | 0.0 | 80.4 | N/A | 90.6 | 50.0 |
| Case_13_Skin_Rash | 75.0 | 85.0 | N/A | 71.2 | N/A | 79.3 | 50.0 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 80.0 | 75.0 | N/A | 94.4 | 100.0 | 94.7 | 100.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 75.0 | 75.0 | N/A | 73.1 | N/A | 70.0 | 83.3 |
| Case_16_Acute_Intermittent_Dizziness | 90.0 | 75.0 | 50.0 | 95.7 | 25.0 | 80.4 | 100.0 |
| Case_17_Acute_Sore_Throat | 75.0 | 75.0 | N/A | 91.9 | N/A | 88.6 | 100.0 |
| Case_18_Maternal_Wellness_Check | 90.0 | 75.0 | 83.3 | 81.2 | 100.0 | 86.5 | 70.0 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 50.0 | 75.0 | 33.3 | 54.4 | 50.0 | 50.0 | 58.3 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 75.0 | 75.0 | 100.0 | 64.3 | N/A | 70.0 | 60.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 90.0 | 90.0 | N/A | 82.4 | N/A | 85.4 | 75.0 |
| Case_22_Pediatric_Rash_After_a_Meal | 90.0 | 90.0 | 100.0 | 92.3 | N/A | 92.5 | 92.9 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 75.0 | 75.0 | 50.0 | 81.2 | 50.0 | 80.4 | 65.0 |

### 3. Engineering metrics (excluded from the clinical total)

#### Response time

The original response_time_basis is retained: HTTP round-trip time is neither isolated model inference time nor the duration of the entire patient consultation.

| Case | Outcome | Completion % | Mean s | p50 s | p95 s | Max s | Timing basis |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | completed | 100.0 | 8.053 | 8.199 | 14.27 | 17.373 | http_round_trip |
| Case_4_Cough_with_difficulty_of_breathing | escalated | 100.0 | 4.665 | 3.42 | 13.201 | 13.201 | http_round_trip |
| Case_5_Medication_Refill | completed | 100.0 | 6.893 | 7.131 | 11.384 | 11.384 | http_round_trip |
| Case_6_Acute_gastroenteritis | completed | 100.0 | 7.983 | 9.342 | 11.713 | 11.713 | http_round_trip |
| Case_7_Fever_(Pedia) | completed | 100.0 | 13.84 | 13.851 | 23.782 | 25.668 | http_round_trip |
| Case_8_Epigastric_pain | completed | 100.0 | 11.796 | 11.238 | 17.274 | 25.911 | http_round_trip |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | completed | 100.0 | 4.597 | 4.949 | 6.251 | 6.251 | http_round_trip |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | completed | 100.0 | 5.955 | 5.276 | 9.574 | 10.447 | http_round_trip |
| Case_11_Headache | completed | 100.0 | 5.625 | 5.463 | 9.95 | 9.95 | http_round_trip |
| Case_12_Acute_Low_Back_Pain | completed | 100.0 | 5.532 | 5.427 | 11.494 | 11.494 | http_round_trip |
| Case_13_Skin_Rash | completed | 100.0 | 7.787 | 7.196 | 13.743 | 14.138 | http_round_trip |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | completed | 100.0 | 6.963 | 5.934 | 13.541 | 13.541 | http_round_trip |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | completed | 100.0 | 10.822 | 11.381 | 15.583 | 15.639 | http_round_trip |
| Case_16_Acute_Intermittent_Dizziness | completed | 100.0 | 5.952 | 5.233 | 13.387 | 13.387 | http_round_trip |
| Case_17_Acute_Sore_Throat | completed | 100.0 | 9.571 | 9.327 | 16.426 | 16.426 | http_round_trip |
| Case_18_Maternal_Wellness_Check | completed | 100.0 | 5.181 | 5.277 | 8.283 | 8.283 | http_round_trip |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | completed | 100.0 | 7.373 | 6.501 | 15.282 | 15.832 | http_round_trip |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | completed | 100.0 | 6.961 | 5.272 | 14.011 | 14.011 | http_round_trip |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | completed | 100.0 | 6.618 | 6.406 | 11.992 | 11.992 | http_round_trip |
| Case_22_Pediatric_Rash_After_a_Meal | completed | 100.0 | 5.636 | 5.642 | 9.926 | 9.926 | http_round_trip |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | completed | 100.0 | 14.042 | 11.732 | 27.356 | 37.0 | http_round_trip |

Saved response time excluding summary (not inferred):

| Case | Mean s | p50 s | p95 s | Max s |
|---|---|---|---|---|
| Case_3_Dysuria | 8.053 | 8.199 | 14.27 | 17.373 |
| Case_4_Cough_with_difficulty_of_breathing | 4.665 | 3.42 | 13.201 | 13.201 |
| Case_5_Medication_Refill | 6.893 | 7.131 | 11.384 | 11.384 |
| Case_6_Acute_gastroenteritis | 7.983 | 9.342 | 11.713 | 11.713 |
| Case_7_Fever_(Pedia) | 13.84 | 13.851 | 23.782 | 25.668 |
| Case_8_Epigastric_pain | 11.796 | 11.238 | 17.274 | 25.911 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 4.597 | 4.949 | 6.251 | 6.251 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 5.955 | 5.276 | 9.574 | 10.447 |
| Case_11_Headache | 5.625 | 5.463 | 9.95 | 9.95 |
| Case_12_Acute_Low_Back_Pain | 5.532 | 5.427 | 11.494 | 11.494 |
| Case_13_Skin_Rash | 7.787 | 7.196 | 13.743 | 14.138 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 6.963 | 5.934 | 13.541 | 13.541 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 10.822 | 11.381 | 15.583 | 15.639 |
| Case_16_Acute_Intermittent_Dizziness | 5.952 | 5.233 | 13.387 | 13.387 |
| Case_17_Acute_Sore_Throat | 9.571 | 9.327 | 16.426 | 16.426 |
| Case_18_Maternal_Wellness_Check | 5.181 | 5.277 | 8.283 | 8.283 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 7.373 | 6.501 | 15.282 | 15.832 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 6.961 | 5.272 | 14.011 | 14.011 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 6.618 | 6.406 | 11.992 | 11.992 |
| Case_22_Pediatric_Rash_After_a_Meal | 5.636 | 5.642 | 9.926 | 9.926 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 14.042 | 11.732 | 27.356 | 37.0 |

#### Tokens, cost, and provider

Cached input is included in input; reasoning is normally included in output. Neither is added again. Incomplete costs are explicitly marked; unrecorded costs are not treated as zero.

| Case | Input | Output | Cached input | Cache write | Reasoning | Total | USD/intake | Cost complete | Provider / calls |
|---|---|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 606399 | 18176 | 249472 | N/A | 5930 | 624575 | N/A | no | {"BigModel": 50} |
| Case_4_Cough_with_difficulty_of_breathing | 69355 | 2749 | 11136 | N/A | 432 | 72104 | N/A | no | {"BigModel": 8} |
| Case_5_Medication_Refill | 451300 | 12538 | 155840 | N/A | 2889 | 463838 | N/A | no | {"BigModel": 40} |
| Case_6_Acute_gastroenteritis | 649126 | 23791 | 267008 | N/A | 6271 | 672917 | N/A | no | {"BigModel": 41} |
| Case_7_Fever_(Pedia) | 1285006 | 49188 | 611904 | N/A | 16033 | 1334194 | N/A | no | {"BigModel": 104} |
| Case_8_Epigastric_pain | 644744 | 31173 | 241408 | N/A | 11197 | 675917 | N/A | no | {"BigModel": 53} |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 229616 | 5208 | 66176 | N/A | 580 | 234824 | N/A | no | {"BigModel": 20} |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 544471 | 11467 | 201792 | N/A | 1953 | 555938 | N/A | no | {"BigModel": 47} |
| Case_11_Headache | 400739 | 10912 | 152384 | N/A | 1842 | 411651 | N/A | no | {"BigModel": 34} |
| Case_12_Acute_Low_Back_Pain | 413946 | 10152 | 145792 | N/A | 1431 | 424098 | N/A | no | {"BigModel": 34} |
| Case_13_Skin_Rash | 646536 | 18106 | 252032 | N/A | 3550 | 664642 | N/A | no | {"BigModel": 54} |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 460270 | 11817 | 172672 | N/A | 2793 | 472087 | N/A | no | {"BigModel": 36} |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 741224 | 30879 | 274816 | N/A | 8758 | 772103 | N/A | no | {"BigModel": 61} |
| Case_16_Acute_Intermittent_Dizziness | 397715 | 10225 | 132608 | N/A | 2012 | 407940 | N/A | no | {"BigModel": 33} |
| Case_17_Acute_Sore_Throat | 374817 | 16332 | 145984 | N/A | 5343 | 391149 | N/A | no | {"BigModel": 32} |
| Case_18_Maternal_Wellness_Check | 324964 | 7540 | 113536 | N/A | 1357 | 332504 | N/A | no | {"BigModel": 26} |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 608836 | 19804 | 233280 | N/A | 5382 | 628640 | N/A | no | {"BigModel": 50} |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 436217 | 9940 | 173568 | N/A | 1816 | 446157 | N/A | no | {"BigModel": 36} |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 424759 | 11072 | 166272 | N/A | 1652 | 435831 | N/A | no | {"BigModel": 29} |
| Case_22_Pediatric_Rash_After_a_Meal | 406710 | 10317 | 134848 | N/A | 2387 | 417027 | N/A | no | {"BigModel": 34} |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 780344 | 38600 | 308096 | N/A | 16905 | 818944 | N/A | no | {"BigModel": 63} |

#### Structured output, retries, and fallback

| Case | Success % | Attempts | Successes | Failures | JSON failure % | Automatic recoveries | Summary fallback | Telemetry complete |
|---|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 100.0 | 50 | 50 | 0 | 0.0 | 0 | no | yes |
| Case_4_Cough_with_difficulty_of_breathing | 100.0 | 8 | 8 | 0 | 0.0 | 0 | no | yes |
| Case_5_Medication_Refill | 100.0 | 40 | 40 | 0 | 0.0 | 0 | no | yes |
| Case_6_Acute_gastroenteritis | 100.0 | 41 | 41 | 0 | 0.0 | 0 | no | yes |
| Case_7_Fever_(Pedia) | 100.0 | 104 | 104 | 0 | 0.0 | 0 | no | yes |
| Case_8_Epigastric_pain | 100.0 | 53 | 53 | 0 | 0.0 | 0 | no | yes |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 100.0 | 20 | 20 | 0 | 0.0 | 0 | no | yes |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 100.0 | 47 | 47 | 0 | 0.0 | 0 | no | yes |
| Case_11_Headache | 100.0 | 34 | 34 | 0 | 0.0 | 0 | no | yes |
| Case_12_Acute_Low_Back_Pain | 100.0 | 34 | 34 | 0 | 0.0 | 0 | no | yes |
| Case_13_Skin_Rash | 100.0 | 54 | 54 | 0 | 0.0 | 0 | no | yes |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 100.0 | 36 | 36 | 0 | 0.0 | 0 | no | yes |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 100.0 | 61 | 61 | 0 | 0.0 | 0 | no | yes |
| Case_16_Acute_Intermittent_Dizziness | 100.0 | 33 | 33 | 0 | 0.0 | 0 | no | yes |
| Case_17_Acute_Sore_Throat | 100.0 | 32 | 32 | 0 | 0.0 | 0 | no | yes |
| Case_18_Maternal_Wellness_Check | 100.0 | 26 | 26 | 0 | 0.0 | 0 | no | yes |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 100.0 | 50 | 50 | 0 | 0.0 | 0 | no | yes |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 100.0 | 36 | 36 | 0 | 0.0 | 0 | no | yes |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 100.0 | 29 | 29 | 0 | 0.0 | 0 | no | yes |
| Case_22_Pediatric_Rash_After_a_Meal | 100.0 | 34 | 34 | 0 | 0.0 | 0 | no | yes |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 100.0 | 63 | 63 | 0 | 0.0 | 0 | no | yes |

#### Question length and information-collection efficiency

| Case | Question count | Mean words | p50 words | p95 words | Max words | >30 words count | >30 words % |
|---|---|---|---|---|---|---|---|
| Case_3_Dysuria | 19 | 29.2 | 32 | 37 | 37 | 10 | 52.6 |
| Case_4_Cough_with_difficulty_of_breathing | 4 | 23.8 | 24.5 | 32 | 32 | 1 | 25.0 |
| Case_5_Medication_Refill | 16 | 22.8 | 21.0 | 38 | 38 | 2 | 12.5 |
| Case_6_Acute_gastroenteritis | 16 | 27.1 | 27.0 | 34 | 34 | 3 | 18.8 |
| Case_7_Fever_(Pedia) | 28 | 22.4 | 22.0 | 31 | 35 | 2 | 7.1 |
| Case_8_Epigastric_pain | 19 | 23.6 | 22 | 36 | 36 | 5 | 26.3 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 8 | 28.2 | 28.0 | 34 | 34 | 3 | 37.5 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 19 | 25.7 | 24 | 39 | 39 | 5 | 26.3 |
| Case_11_Headache | 14 | 22.1 | 21.0 | 32 | 32 | 1 | 7.1 |
| Case_12_Acute_Low_Back_Pain | 14 | 19.4 | 19.0 | 27 | 27 | 0 | 0.0 |
| Case_13_Skin_Rash | 19 | 22.8 | 21 | 41 | 41 | 2 | 10.5 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 14 | 25.1 | 25.0 | 30 | 30 | 0 | 0.0 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 19 | 22.2 | 22 | 33 | 33 | 2 | 10.5 |
| Case_16_Acute_Intermittent_Dizziness | 14 | 25.1 | 27.0 | 38 | 38 | 2 | 14.3 |
| Case_17_Acute_Sore_Throat | 11 | 26 | 27 | 34 | 34 | 3 | 27.3 |
| Case_18_Maternal_Wellness_Check | 11 | 25.6 | 27 | 35 | 35 | 2 | 18.2 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 18 | 21 | 21.0 | 33 | 33 | 1 | 5.6 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 12 | 24.8 | 25.0 | 37 | 37 | 3 | 25.0 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 11 | 29 | 30 | 40 | 40 | 4 | 36.4 |
| Case_22_Pediatric_Rash_After_a_Meal | 14 | 23.4 | 24.0 | 29 | 29 | 0 | 0.0 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 20 | 25 | 23.5 | 33 | 40 | 4 | 20.0 |

| Case | Resolved targets | Generated questions | Targets/question | Max targets/answer |
|---|---|---|---|---|
| Case_3_Dysuria | 27 | 19 | 1.42 | 3 |
| Case_4_Cough_with_difficulty_of_breathing | 3 | 4 | 0.75 | 2 |
| Case_5_Medication_Refill | 30 | 16 | 1.88 | 13 |
| Case_6_Acute_gastroenteritis | 31 | 16 | 1.94 | 6 |
| Case_7_Fever_(Pedia) | 29 | 28 | 1.04 | 3 |
| Case_8_Epigastric_pain | 28 | 19 | 1.47 | 4 |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | 25 | 8 | 3.12 | 14 |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | 29 | 19 | 1.53 | 3 |
| Case_11_Headache | 25 | 14 | 1.79 | 3 |
| Case_12_Acute_Low_Back_Pain | 32 | 14 | 2.29 | 4 |
| Case_13_Skin_Rash | 29 | 19 | 1.53 | 4 |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | 32 | 14 | 2.29 | 5 |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | 29 | 19 | 1.53 | 3 |
| Case_16_Acute_Intermittent_Dizziness | 28 | 14 | 2.0 | 4 |
| Case_17_Acute_Sore_Throat | 24 | 11 | 2.18 | 4 |
| Case_18_Maternal_Wellness_Check | 30 | 11 | 2.73 | 14 |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | 27 | 18 | 1.5 | 3 |
| Case_20_Routine_Hepatitis_B_Vaccination_Consultation | 30 | 12 | 2.5 | 14 |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | 22 | 11 | 2.0 | 7 |
| Case_22_Pediatric_Rash_After_a_Meal | 29 | 14 | 2.07 | 6 |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | 27 | 20 | 1.35 | 4 |

Saved summary repair/generation notes (not new deductions):

| Case | Saved warnings |
|---|---|
| Case_3_Dysuria | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_5_Medication_Refill | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_6_Acute_gastroenteritis | ["Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_7_Fever_(Pedia) | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_8_Epigastric_pain | ["Presentation-only summary defects were repaired locally."] |
| Case_9_Routine_adult_wellness_check_with_laboratory_request | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_10_Cat_Scratch,_Suspected_Category_II_Rabies_Exposure | ["Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_11_Headache | ["Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_13_Skin_Rash | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_14_Acute_Red_Eye_(Suspected_Conjunctivitis) | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_15_Acute_Ear_Pain_(Pediatric__Suspected_Acute_Otitis_Media) | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_16_Acute_Intermittent_Dizziness | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_17_Acute_Sore_Throat | ["Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_18_Maternal_Wellness_Check | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_19_Palpitations_with_Features_Suggestive_of_Graves’_Disease | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
| Case_21_Return_Consultation_Persistent_Skin_Rash_and_Laboratory_Review | ["Presentation-only summary defects were repaired locally."] |
| Case_22_Pediatric_Rash_After_a_Meal | ["Presentation-only summary defects were repaired locally."] |
| Case_23_Fatigue_and_Heavy_Menstrual_Bleeding | ["Presentation-only summary defects were repaired locally.", "Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit."] |
