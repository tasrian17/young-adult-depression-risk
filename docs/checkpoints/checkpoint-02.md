# Checkpoint 2: harmonization, participant flow and young adult sample sizes

Branch: `checkpoint-02-harmonization`. Date: 2026-11-30. No modelling was done. No feature-outcome association was computed in any period.

## What I did

1. Added the 8 `BPQ` files (self-reported hypertension) to the downloads, as you chose (D32). In this fresh session all 134 existing files were downloaded again and matched their recorded checksums byte for byte.
2. Wrote `src/codebook.py`. It saves all 142 CDC documentation pages and parses them into `data/codebook/` (variables, value codes with counts and skip targets, and the text sections such as mode of administration). The tests check the harmonization against these tables (D40).
3. Wrote the harmonization: `src/harmonize_spec.py` (what each feature is and where it comes from), `src/harmonize.py` (the recodes, with a reason for every missing value), `src/scoring.py` (PHQ-9, 7-item and 6-item scores, reusable for CCHS), `src/weights.py` (NCHS weight rescaling) and `src/nhanes_io.py` (reading, with the SAS zero fix).
4. Built `data/processed/`: one Parquet file per period plus a missing-reason file for each (4 MB in total).
5. Wrote `src/flow.py`: participant flow (table and figure), sample sizes, complete cases, missingness, the no-answer breakdown, the sleep rounding-rule comparison and the Data Brief 527 check.
6. Wrote `docs/harmonization.md` (decisions and reasons). `docs/harmonization_table.md` and `docs/data_dictionary.md` are generated from the code, and a test keeps them in step.
7. Recorded NCHS response rates for every cycle in `data/reference/nhanes_response_rates.csv`, parsed by script from the NCHS PDFs.
8. Added 45 tests (67 in total, all passing) and `make codebooks`, `make harmonize`, `make flow` and `make docs`. `make all` runs everything from a fresh clone in about 35 seconds once the data are downloaded.
9. Logged D32 to D46 in `docs/decisions.md`.

## Key numbers: young adults with a complete PHQ-9

From `results/tables/participant_flow.csv`. A separate test with no shared code recounts these from the raw files and gets the same numbers.

| Period | Examined, 18-25 | Complete PHQ-9 | PHQ-9 ≥ 10 | Complete on all main predictors | of whom PHQ-9 ≥ 10 |
|---|---|---|---|---|---|
| 2005-2016 | 5,546 | 5,036 | 371 | 3,388 | 251 |
| 2017-March 2020 | 1,180 | 1,108 | 117 | 896 | 99 |
| Aug 2021-Aug 2023 | 643 | 574 | 136 | 461 | 110 |

All adults with a complete PHQ-9: 31,191 (2005-2016), 8,276 (2017-March 2020) and 5,455 (2021-2023). Per cycle, young adults with a complete PHQ-9 range from 720 (2015-2016) to 1,065 (2005-2006). The flow figure is `results/figures/participant_flow.png`.

**Is the recent period big enough?** 574 young adults, 136 of them positive. That is probably enough for a single prevalence estimate and for testing a model trained elsewhere. It is thin for anything finer:
- With all 16 main predictors (23 model terms after one-hot coding), the complete-case recent young adult sample gives about 4.8 positives per term (110 / 23).
- Young adult race and ethnicity groups in 2021-2023 have 71 to 267 people and 14 to 56 positives. Mexican American, non-Hispanic Black and other Hispanic young adults each have 25 or fewer positives.
- 2021-2023 had no oversampling by race, Hispanic origin or income (DEMO_L).

## Surprises

1. **Sleep measurement changes in 2015, not 2017** (correction to my plan). The CDC notes show sleep hours were asked directly through 2013-2014 and derived from bed and wake times from 2015-2016. The 2015-2016 codebook's question-text field still shows the old direct question, which misled me at planning. The break is large: weighted long sleep (9 hours or more) is 8.3% in 2013-2014 and 21.8% in 2015-2016; under 6 hours goes from 12.3% to 6.3%. So the 2005-2016 period mixes two sleep methods, and any comparison across 2015 mixes real change with method. This matters for Aim 2 and directly for Aim 3.
2. **Data Brief 527 reproduced exactly.** For 2021-2023, all nine adult age-by-sex groups match the published sample sizes and weighted percentages to one decimal (for example ages 20-39: n = 1,338 and 16.6%). This confirms the scoring, the complete-item rule and the weights.
3. **Alcohol also moved to self-administration in 2021-2023** (ACASI, ALQ_L), like the PHQ-9. Alcohol comparisons across periods are therefore confounded with mode too.
4. **Ages 18-19 are missing by design in early cycles.** Adult alcohol questions start at 20 until 2010 (1,038 young adults affected). Adult smoking questions start at 20 until 2012; 18-19 year olds got youth ACASI questions instead. For 2005-2010 the youth questions only allow "smoked in the past 30 days". In 2011-2012, where both are available, only 36 of 72 such 18-19 year olds had smoked 100 cigarettes, so the 2005-2010 definition is broader than the adult one.
5. **Two silent-error traps, both caught by tests.** (a) `pandas.read_sas` returns 0 as 5.4e-79, so every "not at all" PHQ-9 answer would have failed `== 0` tests. (b) `ALQ140Q` uses 7777/9999 for refused/don't know in 2005-2008 but 777/999 in 2009-2010; a "don't know" would have become 9,999 heavy-drinking days.
6. **No-answer rate rose in 2021-2023**, from 7.4% to 12.9% of examined adults, and from 11.3% to 22.8% among adults born outside the US (5.8% to 10.4% among US-born adults). This fits the new rule that PHQ-9 respondents must read English or Spanish, but it cannot be separated from the general fall in response.
7. **Young adults had the lowest exam response in 2021-2023**: 21.0% at ages 20-29, against 25.6% overall and 43.1% at 20-29 in 2017-March 2020 (NCHS tables).
8. **2005-2006 oversampled pregnant women.** Setting BMI to missing in pregnancy removes BMI for 134 of 623 participants aged 20-25 in that cycle.
9. The CDC 2011-2012 BMX page prints no value table for `BMXBMI`; that one count check is skipped, with a note.

## Your four additions

| Addition | What I did |
|---|---|
| 1. Sleep method | harmonization.md section 3 and the generated table state that cross-period sleep comparisons mix real change with the method change, with the same reasoning as BP. Rounding rule: bands apply to the reported value, so half hours fall to the lower band (the same as rounding down). Rounding half up is the stated alternative. Both are unit-tested and compared in `sleep_band_rules.csv`. The method change is in 2015, not only 2017 (surprise 1). Aim 3 proposal: below. |
| 2. `SLQ050` | `dev_only`; harmonization.md says the recent-period ablation can use sleep hours only. Listed as a Checkpoint 3 decision. |
| 3. Language rule in the flow | Not possible as its own step: DEMO_L has no language, interpreter or proxy variables. The flow shows "answered at least one PHQ-9 item" in every period, and `no_phq_answers.csv` shows what can be shown (surprise 6). |
| 4. Data Brief 527 | Weighted prevalence point estimates only, for the nine published adult groups. No associations anywhere. |

## Assumptions

- The CDC analytic notes override the codebook's question-text field when they disagree (sleep, 2015-2016).
- People with fewer than 12 lifetime drinks in 2005-2016 (not asked about the past year) are coded as not drinking in the past year.
- Borderline diabetes is coded as no diabetes.
- Measured BP is the mean of all valid readings; a diastolic reading of 0 is not valid.
- 2005-2010 18-19 year olds who tried cigarettes but did not smoke in the past 30 days are "not current" for the binary flag and missing for the three-level status.

## What I checked and how

| Check | How | Result |
|---|---|---|
| Downloads unchanged since Checkpoint 1 | Fresh download, SHA-256 against the manifest | 134 of 134 match; 8 BPQ files added |
| Data counts equal CDC codebook counts | Every code and range, for every variable read (562 variable-cycle pairs) | All match (1 page has no table) |
| Refused/don't know codes | Spec against CDC labels, every cycle | Match; found the `ALQ140Q` difference |
| Source variables exist where used | Spec against the codebook catalog | All present |
| Catalog matches the live CDC site | 10 random variable-cycle pairs re-fetched | 10 of 10 identical |
| Complete PHQ-9 and positive counts | Independent recount from the raw files, no shared code | Identical in all 8 cycles |
| Weights | NCHS tutorial example reproduced; period weights sum to the period's mean population | Pass |
| Strata | No stratum number is shared across cycles | Pass |
| PHQ-9 and 7-item scoring, SAS zeros, bands, bins | Unit tests | Pass |
| External benchmark | Data Brief 527, 2021-2023, 9 groups | Exact match |
| Reproducible output | Harmonization run twice | Parquet byte-identical |
| Generated docs current | Test regenerates and compares | Pass |
| Tests | `make all` | 67 passed |
| Style | Em dash scan of docs and code | None found |

## Decisions for Checkpoint 3 (analysis plan)

1. **Ages 18-19 in early cycles.** Multiple imputation of the by-design gaps, or a 20-25 sensitivity analysis, or both (D35).
2. **Sleep in Aim 3** (my proposal for you to judge). (a) Compare sleep associations across periods only within the derived-times era: 2015-2016 against 2017-March 2020 against 2021-2023. Present 2005-2014 against later cycles as not comparable. (b) In pooled models, include the measurement method as a term. (c) For the transfer model trained on 2005-2016, add a sensitivity version trained on 2015-2016 only (same sleep method as the test periods). That version has far fewer cases (720 young adults, 58 positives).
3. **Recent-period sleep ablation** uses sleep hours only (no `SLQ050`). Development-period ablation run with and without `SLQ050`.
4. **Physical activity in 2005-2006**: keep (concept-level harmonization) or drop that cycle for this feature.
5. **Heavy drinking**: use only from 2011, or not at all.
6. **Matched cutoff** for the 7-item score, plus at least one alternative.
7. **Small-group reporting rules** (for example, NCHS presentation standards for proportions) to replace the provisional n < 30 / fewer than 10 positives flags.
8. **Scope of analyses inside the recent young adult group**, given about 4.8 positives per model term with all main predictors.

## Next (only after you say "approved")

Checkpoint 3: `docs/analysis_plan.md` with every model, metric, subgroup and replication criterion, including the decisions above and those carried from Checkpoint 1 (D14, D15, D16, D25, D30).
