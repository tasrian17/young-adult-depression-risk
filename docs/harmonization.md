# Harmonization: decisions and reasons

This file explains how each NHANES variable was made comparable across the eight cycles and three periods, and why. The full cycle-by-cycle detail (source variables, CDC wording, codes, target ages, mode) is generated from the code in `docs/harmonization_table.md`. The columns of the processed files are listed in `docs/data_dictionary.md`. Decisions are numbered in `docs/decisions.md` (D32 onward).

Every statement about a variable below was checked against the CDC codebook page for that file. The pages are saved by `make codebooks` and parsed into `data/codebook/`. Tests check the spec against them (see "How this was verified" at the end).

## 1. Sample, periods and weights

- **Who is in the processed files.** Every participant examined in the Mobile Examination Center (MEC, `RIDSTATR = 2`) aged 18 or older. Every such person has a row in the depression screener file. People who did not answer it have all nine items blank.
- **Periods.** 2005-2016 (six 2-year cycles), 2017-March 2020 (one 3.2-year release, `P_` files) and August 2021-August 2023. No 2017-2018 (`_J`) files are used.
- **Weights.** The PHQ-9 is collected in the MEC in every cycle, so MEC exam weights apply (`WTMEC2YR`, or `WTMECPRP` for 2017-March 2020). The NHANES weighting tutorial says that, from 2001 on, combined weights are formed "by simply dividing the two-year sample weights by the number of two-year cycles in the analysis". Its example 5 says the 3.2-year release is weighted by its share of the combined years (2/5.2 and 3.2/5.2 when combined with 2015-2016). So:
  - within 2005-2016, each cycle's weight is multiplied by 2/12 (`wt_period`);
  - pooled across all three periods (only for Aim 3 models), 2-year cycles are multiplied by 2/17.2 and 2017-March 2020 by 3.2/17.2 (`wt_pooled`). The tutorial also says to "exercise caution when combining August 2021-August 2023 with earlier cycles".
  - Lab analyses in 2021-2023 must use the phlebotomy weight `WTPH2YR`. The GHB_L, TCHOL_L and HSCRP_L notes say it "should be used for analyses that use variables derived from blood analytes". This is `wt_lab_cycle`.
- **Variance.** Pseudo-strata (`SDMVSTRA`) do not overlap across cycles (44-58 in 2005-2006 up to 173-187 in 2021-2023), so they can be used as they are when cycles are pooled. A test checks this.

## 2. Outcome

- PHQ-9 total = sum of `DPQ010` to `DPQ090`, each 0 to 3. All nine must be valid. Codes 7 (refused) and 9 (don't know) are missing. `DPQ100` is never used.
- Shortened scores for Aim 2: seven items without sleep (`DPQ030`) and tiredness (`DPQ040`), and six items also without appetite (`DPQ050`, D16). The matched cutoff is set in `analysis_plan.md` at Checkpoint 3.
- **Mode change.** Up to 2017-March 2020 the questions were read by an interviewer in the MEC (CAPI). In 2021-2023 they were self-administered on a computer with audio (ACASI). DPQ_L: "In previous NHANES, these questions were administered as part of the face-to-face MEC Interview." Mode and period cannot be separated, because everyone in 2021-2023 used ACASI and nobody before did (D14).
- **New eligibility rule.** DPQ_L: "Participants aged 12 years and older who were able to understand and read English or Spanish were eligible. The interview was not administered to participants needing a proxy informant or interpreter." Data Brief 527 states: "About 89% of the participants answered the questions on depression symptoms in English or Spanish." DEMO_L has no language, interpreter or proxy variables, so this rule cannot be shown as its own step in the flow. Section 6 shows what the data do allow.
- **Check against NCHS.** For 2021-2023, our counts and weighted prevalence of PHQ-9 ≥ 10 equal Data Brief 527 exactly in all nine age-by-sex groups it publishes for adults (for example ages 20-39: n = 1,338 and 16.6% in both; `results/tables/check_data_brief_527.csv`). This is a weighted point estimate only, used to confirm the scoring, the complete-item rule and the weights. It is not a result.

## 3. Main features

These may enter the main models (`MAIN_PREDICTORS` in `src/harmonize_spec.py`): age, sex, race and Hispanic origin, income-to-poverty ratio, sleep hours, current smoking, drinking frequency, drinks per drinking day, leisure-time activity, BMI, diabetes, current asthma, self-reported hypertension, insurance, routine place for care, and adult food security.

### Demographics
- Race and Hispanic origin uses `RIDRETH1` (5 groups), the only version in all cycles. `RIDRETH3`, which separates non-Hispanic Asian adults, starts in 2011 and is kept as a secondary column.
- Income-to-poverty ratio (`INDFMPIR`) has the same codes in every cycle (0 to 4.99, 5 = 5 or more). The CDC label says "poverty threshold" in 2005-2010 and "poverty guidelines" from 2011. The bands (<1, 1-<2, 2-<4, ≥4) are the ones used in Data Brief 527.
- 2021-2023 had "no person-level oversampling by race and Hispanic origin and income" (DEMO_L), so those groups have fewer participants than before (section 7).

### Sleep (Aim 2 depends on it)
Sleep stays in the main model, but its measurement changes twice:

| Cycles | Variable | How it was measured (CDC notes) |
|---|---|---|
| 2005-2014 | `SLD010H` | Asked directly: "How much sleep do you usually get at night on weekdays or workdays?" Whole hours; 12 = "12 hours or more". |
| 2015-2016 | `SLD012` | Calculated from usual "go to sleep" and wake times (`SLQ300`, `SLQ310`), "rounded to the nearest half hour". |
| 2017-2023 | `SLD012` | Calculated from usual "fall asleep" and wake times, rounded to the nearest half hour; 2 = "less than 3 hours", 14 = "14 hours or more". |

A correction to my Checkpoint 2 plan: I had placed the switch to bed and wake times at 2017. The SLQ_I analytic notes show it happened in 2015, inside the 2005-2016 period. The SLQ_I codebook's question-text field still shows the old direct question, which is how I first misread it. The notes are followed here, and the generated table carries a caution.

**What this means.** Any comparison of sleep, or of sleep associations, across cycles or periods mixes real change with the method change. This is the same reasoning as for blood pressure (section 4). The 2005-2016 period itself mixes two methods. The size of the break is large. Weighted shares of adults (sleep only, no outcome; `results/tables/sleep_band_rules.csv`):

| Band | 2013-2014 (asked) | 2015-2016 (derived) | 2017-March 2020 (derived) |
|---|---|---|---|
| < 6 h | 12.3% | 6.3% | 8.5% |
| 6 to < 7 h | 22.4% | 13.2% | 15.1% |
| 7 to < 9 h | 57.0% | 58.8% | 56.0% |
| ≥ 9 h | 8.3% | 21.8% | 20.4% |

A rise in long sleep from 8.3% to 21.8% in two years is not plausible as real change. One possible reason, not tested here: hours derived from going-to-sleep and wake times include any time awake in bed, while a direct estimate may not.

**Rounding rule.** Bands (< 6, 6-< 7, 7-< 9, ≥ 9) are applied to the value as reported. A half-hour value such as 6.5 falls in 6-< 7. That is the same as rounding half hours down to the whole hour, and it bands a whole-hour answer of 6 in the same place. About a third of derived values are half hours (32.9% in 2015-2016). The pre-stated alternative rounds half hours up (6.5 counts as 7). It moves the 2015-2016 long-sleep share further from 2013-2014 (30.9% against 8.3%), so the primary rule is the less disruptive one. Neither rule removes the break. Unit tests cover both rules. Hours are limited to 3-12 because 12 is the top code before 2015 and "under 3" is one code from 2017.

**Trouble sleeping (`SLQ050`).** "Ever told a doctor you had trouble sleeping" exists in 2005-March 2020 with the same wording and codes, and is absent in 2021-2023 (SLQ_L: "questions on sleep disorders included in previous cycles were not asked"). It is `dev_only`. In the recent period the sleep ablation can only use sleep hours (Checkpoint 3 decision).

### Smoking
Current smoking (adult definition) is: smoked at least 100 cigarettes in life (`SMQ020`) and now smokes every day or some days (`SMQ040`). Adults answered in the household interview.

The problem is 18-19 year olds in 2005-2012. The adult questions targeted ages 20+ until 2012 and 18+ from 2013. Before 2013, 18-19 year olds answered youth questions by ACASI in the MEC (`SMAQUEX2 = 2`):
- 2011-2012: lifetime cigarettes (`SMQ621`, with a "100 or more" category) and days smoked in the past 30 (`SMD641`). This allows the adult definition, except that "now" becomes "in the past 30 days".
- 2005-2010: only "ever tried" (`SMQ620`) and past-30-day days (`SMD641`). There is no lifetime count, so "current" can only mean any smoking in the past 30 days.

The second definition is broader. In 2011-2012, where both are available, only 36 of the 72 18-19 year olds who smoked in the past 30 days had smoked 100 or more cigarettes. So in 2005-2010 current smoking among 18-19 year olds is likely overstated relative to the adult definition. `smoke_def` records which definition applies to each person. The three-level `smoke_status` is left missing (`not_comparable`) for 2005-2010 18-19 year olds who tried cigarettes but did not smoke in the past 30 days, because former smokers and experimenters cannot be told apart.

### Alcohol
- 2005-2016: `ALQ101`, `ALQ110` and past-12-month frequency `ALQ120Q` × `ALQ120U`. 2017-2023: `ALQ111` and `ALQ121` (frequency categories). Both map exactly to four bins: none, less than monthly (1-11 days a year), monthly (12-51), weekly or more (52+). A unit test checks the mapping.
- People with fewer than 12 drinks in their life were not asked about the past year before 2017 and are coded "none". From 2017 everyone who ever had a drink is asked. This is a small definitional difference.
- Drinks per drinking day (`ALQ130`) exists in all cycles; it is limited to 15 because 15 is the top code from 2015. Non-drinkers are 0.
- **18-19 year olds in 2005-2010 were not asked.** The adult alcohol questions targeted 20+ until 2010 and 18+ from 2011. The youth file (`ALQY`) is public only for 2009-2010, with different questions, so it is not used. These values are coded `not_asked_age`: 1,038 young adults with a complete PHQ-9 (section 7). How to handle them is a Checkpoint 3 decision (D35).
- **Mode change.** ALQ_L: for adults "questions were self-administered using the ... ACASI system". Before, an interviewer asked them in the MEC (CAPI). Self-administration often changes what people report about drinking, so cross-period comparisons of alcohol mix real change with mode, like the PHQ-9.
- The heavy-drinking item changes threshold in 2011 (5+ drinks for everyone before; 4+ for women and 5+ for men after). It is kept as a secondary column only.

### Physical activity
Three different instruments. The harmonized feature is "any moderate or vigorous leisure-time activity":
- 2005-2006: vigorous or moderate activity in leisure time or at school in the past 30 days, at least 10 minutes (`PAD200`, `PAD320`; "unable to do activity" is coded no).
- 2007-2020: recreational vigorous or moderate activity of at least 10 minutes (`PAQ650`, `PAQ665`); "in a typical week" is added from 2013-2014.
- 2021-2023: how often you do moderate or vigorous leisure-time activity (`PAD790Q`, `PAD810Q`), with no minimum duration.

The concept is the same; the wording and reference period are not. Comparability is labelled `concept`.

### BMI
`BMXBMI` is the same in all cycles. BMI is set to missing during pregnancy where pregnancy status is known (`RIDEXPRG`, recorded for females 20-44, or 8-59 in 2005-2006). 2005-2006 oversampled pregnant women, so this removes 134 of 623 20-25 year olds' BMI in that cycle. Pregnancy is not recorded for 18-19 year olds after 2005-2006.

### Conditions, insurance, access, food
- Diabetes (`DIQ010`, borderline counted as no), current asthma (`MCQ010` and `MCQ035`), and self-reported hypertension (`BPQ020`) have the same codes in every cycle and are asked well below age 18.
- Insurance (`HIQ011`) and routine place for care (`HUQ030`) are the same in every cycle.
- Adult food security (`FSDAD`) comes from the same 10 adult items in every cycle. FSQ_L asks users to be "cautious when comparing data from NHANES August 2021-August 2023 with previous survey cycles" because the household items about children were dropped. The household measure (`FSDHH`) is not in 2021-2023 and is not used.
- In 2021-2023 every household-interview module (sleep, smoking, activity, conditions, insurance, access, food security, demographics) could be done "in the home or by telephone". Before, it was in the home only.

## 4. Decisions you asked for: blood pressure and CRP

**Blood pressure (D33).** Measured blood pressure changes method at the 2017 period boundary: auscultatory with a mercury sphygmomanometer (`BPX`) through 2015-2016, oscillometric (`BPXO`) after. BPXO_L notes that both were used in 2017-2018 and cites an NCHS comparison study (Ostchega et al., 2021). The study's results are not used here, because I have not read the report. Any shift between methods is confounded with period, so measured BP cannot be compared across periods or used in the transfer model. Decision, as you chose: the main model uses self-reported hypertension (`BPQ020`, same wording "ever been told by a doctor or other health professional that you had hypertension", target 16+, all eight cycles; BPQ files added to the downloads). Mean measured BP (all valid readings; a diastolic 0 is not valid) is kept with its method recorded, for within-period secondary use only. Self-report depends on having been checked by a doctor, which is related to insurance and access; this is noted for the analysis plan.

**C-reactive protein (D34).** CRP is absent in 2011-2014, and the assay changes: `LBXCRP` (mg/dL, 2005-2010) and high-sensitivity `LBXHSCRP` (mg/L, 2015 on). Decision: not in the main model. hs-CRP is harmonized for 2015-2023 as a secondary variable. 2005-2010 CRP is kept as a separate column (converted to mg/L) and never pooled with hs-CRP.

**Other labs (D34).** Glycohemoglobin and total cholesterol exist in every cycle. In 2021-2023 they need the phlebotomy weight. Decision: harmonized, used only in a secondary "with biomarkers" model, so the main model has one MEC weight in every period. In 2021-2023 a glycohemoglobin value of 0 means "No Lab Result" and is set to missing.

## 5. Secondary, descriptive and excluded

- **Secondary:** race with Asian (2011 on), sleep band under the alternative rule, heavy drinking, a count of nine doctor-told conditions (20+ only; COPD and bronchitis left out because their questions change), self-rated health (`HUQ010`, for the 7.6 ablation only, because it overlaps with mood), labs, measured BP.
- **Descriptive only:** education and marital status (asked at 20+, so missing by design at 18-19), pregnancy, and birthplace (2011 on, used in section 6).
- **Excluded from all models:** `DPQ100`; every PHQ item as a predictor; "saw a mental health professional in the past 12 months" (`HUQ090`), which is a consequence of symptoms. Its 2021-2023 wording also changes, to "receive counseling or therapy from a mental health professional".
- **Deferred:** antidepressant use. It is built at Checkpoint 5 for the ablation, in 2005-March 2020 only, because 2021-2023 has no drug names (D15).

## 6. Who has no PHQ-9 answers (the 2021-2023 language rule)

`results/tables/no_phq_answers.csv`. The share of examined adults with a screener record but no answers was 7.4% in 2017-March 2020 and 12.9% in 2021-2023 (8.9% to 12.4% in the 2005-2016 cycles).
- Before 2021, the gap is almost entirely people with no MEC interview recorded, or with a proxy. Among those with an MEC interview and no interpreter, 1.3% or less had no answers in every cycle. From 2011, people interviewed with an interpreter mostly did answer (1.5% to 5.5% had no answers).
- 2021-2023 releases no interpreter, proxy or language variables, so the language and reading rule cannot be isolated.
- What can be shown: from 2017-March 2020 to 2021-2023, the no-answer share rose from 11.3% to 22.8% among adults born outside the US, and from 5.8% to 10.4% among US-born adults. It rose from 7.8% to 16.0% among Hispanic adults and from 7.2% to 12.3% among others. The larger rise among people born elsewhere fits the new rule, but these figures cannot separate it from the general fall in response.

## 7. Sample sizes (before any modelling)

Young adults (18-25) with a complete PHQ-9, and how many screen positive (PHQ-9 ≥ 10). From `results/tables/participant_flow.csv`; independently recounted from the raw files by `tests/test_independent_recount.py`.

| Period | Examined 18-25 | Complete PHQ-9 | PHQ-9 ≥ 10 | Also complete on main predictors | of whom PHQ-9 ≥ 10 |
|---|---|---|---|---|---|
| 2005-2016 | 5,546 | 5,036 | 371 | 3,388 | 251 |
| 2017-March 2020 | 1,180 | 1,108 | 117 | 896 | 99 |
| Aug 2021-Aug 2023 | 643 | 574 | 136 | 461 | 110 |

Per cycle (complete PHQ-9, positives): 2005-2006 1,065 (58); 2007-2008 743 (64); 2009-2010 824 (72); 2011-2012 829 (61); 2013-2014 855 (58); 2015-2016 720 (58).

What limits the young adult sample:
- 2005-2016: 1,038 young adults lack alcohol data by design (18-19 year olds in 2005-2010; 4 more are refused or blank), which explains most of the drop from 5,036 to 3,388. Income is missing for 406.
- 2021-2023: losses come from income (83 missing) and food security (53), not by-design gaps.
- 2021-2023 subgroups of young adults are small: 75 Mexican American, 71 non-Hispanic Black and 73 other Hispanic adults with a complete PHQ-9, with 14 to 25 positives each. Estimates for these groups in the recent period will be imprecise. `results/tables/sample_sizes.csv` flags cells with n < 30 or fewer than 10 positives. These thresholds are only a first screen; the reporting rules are fixed at Checkpoint 3.

## 8. Response rates (NCHS)

Unweighted response rates fell steadily, and sharply in 2021-2023 (`data/reference/nhanes_response_rates.csv`, from the NCHS response-rate tables):

| Cycle | Interview, all ages | Exam, all ages | Exam, 20-29 |
|---|---|---|---|
| 2005-2006 | 80.45% | 77.36% | 77.70% |
| 2009-2010 | 79.4% | 77.3% | 78.4% |
| 2013-2014 | 71.0% | 68.5% | 68.7% |
| 2015-2016 | 61.3% | 58.7% | 55.7% |
| 2017-March 2020 | 51.0% | 46.9% | 43.1% |
| 2021-2023 | 34.5% | 25.6% | 21.0% |

All cycles are in the generated table. The 2021-2023 table gives 34.5% and 25.6%. The NCHS brief overview cited at Checkpoint 1 gives 34.6% and 25.7%. Both are NCHS figures; the 0.1-point gap is noted, not resolved. Young adults aged 20-29 had the lowest exam response in 2021-2023 (21.0%). Weights adjust for nonresponse, but a 21% response rate leaves more room for nonresponse bias than earlier cycles, and this matters most for exactly the group this project studies.

## 9. How this was verified

- For every raw variable the pipeline reads (562 variable-cycle pairs), the value counts in our files equal the counts printed in the CDC codebook (`tests/test_harmonize.py::test_raw_counts_match_codebook`). One exception: the 2011-2012 BMX page prints no value table for `BMXBMI`.
- The codes treated as refused or don't know are exactly the codes CDC labels so, in every cycle. This test caught a real error during the build: `ALQ140Q` uses 7777 and 9999 in 2005-2008 but 777 and 999 in 2009-2010.
- Every source variable exists in the codebook for every cycle where it is used.
- Ten randomly chosen variable-cycle pairs were re-fetched from the live CDC pages and matched the saved catalog exactly.
- `pandas.read_sas` returns the stored value 0 as about 5.4e-79. Without a fix every "not at all" PHQ-9 answer would have failed `== 0` tests. `src/nhanes_io.py` sets these to exactly 0, with a test.
- The Data Brief 527 match in section 2.
