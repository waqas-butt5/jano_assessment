# Pediatric blood pressure reference classification

Implemented November24,2026. A single reading is classified against age, reference sex and measured height. This is not a hypertension diagnosis. Stage1/2 reading categories are not the platform's L1/L2/L3 levels.

## Reference and reproducibility

- AAP2017, Flynn et al., Pediatrics140(3):e20171904, DOI [10.1542/peds.2017-1904](https://doi.org/10.1542/peds.2017-1904).
- Table3 defines categories/absolute caps; Tables4/5 contain boys'/girls' age/height values.
- Original guideline [public PDF copy](https://www.heartuniversity.org/wp-content/uploads/aap-2017-guidelines-screening-and-management-of-high-blood-pressure.pdf), PDF pages9–10 and12–13 for the1–12-year rows.
- `clinical_rules/pediatric_bp_aap2017.json` records the URL, PDF SHA-256, source page, all24 age/sex rows and168 height columns. Numeric data were extracted from the original table, structurally checked, and the four source pages visually inspected. Golden tests independently anchor values from each page.
- PDF parsing is not a runtime dependency. Runtime uses Python standard library plus the checked-in reference data.

## Algorithm

1. Require age1 to less than13 years, sexM/F matching the published reference, current measured height in cm and both BP components. Use completed-year rows. Younger infants retain a separate not-evaluable result; age13+ retains the existing adolescent rules.
2. Use the published measured-height columns. An exact grid point uses that column. Between columns, classify at both adjacent published columns. Return a category only when both agree; otherwise return `boundary_uncertain` with the possible categories.
3. Do not interpolate an invented exact BP percentile or extrapolate outside the5th–95th height columns. Return not-evaluable for missing/nonfinite/unsupported inputs or inconsistent BP pairs.
4. Compare both SBP/DBP and use the higher category. Apply Table3 absolute caps as well as percentile thresholds: elevated usesP90 or120/80, stage1 usesP95 or130/80, stage2 usesP95+12 or140/90, choosing the lower applicable threshold.
5. Store reference columns, age group, table/page and height measurement ID with the measurement assessment. Below-high-BP thresholds does not evaluate hypotension or establish general safety.

## HTTP inputs and behavior

Backend age/sex come from Context.patient. Current height comes from this consultation's valid `height_cm` measurement, not guessed from a prior visit or free text. Height can be submitted first or in the same submission as BP; same-submission height is assessed first. Each BP pair should share device/source/timestamp so it forms one measurement group. A split or incomplete pair remains not-evaluable rather than inventing a pair.

Missing height is explicitly flagged for review; the model can request the existing stadiometer measurement. An independent automatic height-fetch/reassessment task is not added here. After height is collected, subsequent BP measurements use it.

Abnormal readings currently follow the existing repeat and L2-review route. `stage_2_range` does not automatically activateL3: the user requested clarification of reading classification, and has not yet confirmed this new pediatric routing policy. Existing emergency text/other critical rules remain independent. This code does not claim to implement the guideline's complete emergency, hypotension, confirmatory auscultation, averaging or multi-visit diagnosis protocol.

No environment-variable change is needed. The source is AAP2017; the local clinical owner still needs to confirm adoption and deployment of the reference/routing policy for the intended population.
