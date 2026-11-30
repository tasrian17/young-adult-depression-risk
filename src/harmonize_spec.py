"""The harmonization specification: what each harmonized feature is and where it comes from.

This module is data, not logic. ``src/harmonize.py`` implements the recodes;
``src/report_harmonization.py`` turns this spec and the parsed CDC codebooks
into ``docs/harmonization_table.md`` and ``docs/data_dictionary.md``; the
tests check the spec against the codebooks.

Two tables:

``SOURCE_VARS``
    Every raw NHANES variable the pipeline reads, its component, and the
    codes treated as missing (refused, don't know). A test checks that these
    codes are exactly the codes the CDC codebook labels "Refused" or
    "Don't know" for that variable, in every cycle where it is used.

``FEATURES``
    Every harmonized column, with its status:

    - ``main``: may enter the main models (available and comparable enough
      in all three periods).
    - ``secondary``: harmonized for a named secondary analysis only.
    - ``dev_only``: missing in 2021-2023; for development-period analyses.
    - ``descriptive``: for tables only (for example asked only at 20+).
    - ``excluded``: never a model feature (treatment-related or outcome).
    - ``outcome``, ``design``, ``id``: outcome, survey design, identifiers.
"""

from dataclasses import dataclass, field

ALL_CYCLES = ("2005-2006", "2007-2008", "2009-2010", "2011-2012", "2013-2014",
              "2015-2016", "2017-2020", "2021-2023")
EARLY_2005_2010 = ALL_CYCLES[:3]
EARLY_2005_2012 = ALL_CYCLES[:4]
CYCLES_2005_2016 = ALL_CYCLES[:6]
CYCLES_2011_ON = ALL_CYCLES[3:]
CYCLES_2015_ON = ALL_CYCLES[5:]
CYCLES_2017_ON = ALL_CYCLES[6:]

RF = (7, 9)            # 7 = Refused, 9 = Don't know
RF2 = (77, 99)
RF3 = (777, 999)
RF4 = (7777, 9999)


@dataclass(frozen=True)
class SourceVar:
    """A raw NHANES variable read by the pipeline."""

    component: str
    missing: tuple = ()          # codes meaning refused or don't know
    cycles: tuple = ALL_CYCLES   # cycles where the pipeline reads it
    other_missing: tuple = ()    # other codes treated as missing (e.g. "No lab result")
    missing_by_cycle: tuple = () # ((cycle, codes), ...) where a cycle differs

    def missing_in(self, cycle: str) -> tuple:
        """Return the refused and don't know codes used in a given cycle."""
        return dict(self.missing_by_cycle).get(cycle, self.missing)


SOURCE_VARS = {
    # Demographics and design
    "RIDSTATR": SourceVar("DEMO"),
    "RIDAGEYR": SourceVar("DEMO"),
    "RIAGENDR": SourceVar("DEMO"),
    "RIDRETH1": SourceVar("DEMO"),
    "RIDRETH3": SourceVar("DEMO", cycles=CYCLES_2011_ON),
    "INDFMPIR": SourceVar("DEMO"),
    "RIDEXPRG": SourceVar("DEMO"),
    "DMDEDUC2": SourceVar("DEMO", RF),
    "DMDMARTL": SourceVar("DEMO", RF2, cycles=CYCLES_2005_2016),
    "DMDMARTZ": SourceVar("DEMO", RF2, cycles=CYCLES_2017_ON),
    "DMDBORN4": SourceVar("DEMO", RF2, cycles=CYCLES_2011_ON),
    "SDDSRVYR": SourceVar("DEMO"),
    "SDMVSTRA": SourceVar("DEMO"),
    "SDMVPSU": SourceVar("DEMO"),
    "WTMEC2YR": SourceVar("DEMO", cycles=CYCLES_2005_2016 + ("2021-2023",)),
    "WTMECPRP": SourceVar("DEMO", cycles=("2017-2020",)),
    "MIAINTRP": SourceVar("DEMO", cycles=ALL_CYCLES[:7]),
    "MIAPROXY": SourceVar("DEMO", cycles=ALL_CYCLES[:7]),
    "MIALANG": SourceVar("DEMO", cycles=ALL_CYCLES[:7]),
    # Depression screener
    **{f"DPQ0{i}0": SourceVar("DPQ", RF) for i in range(1, 10)},
    "DPQ100": SourceVar("DPQ", RF),
    # Sleep
    "SLD010H": SourceVar("SLQ", RF2, cycles=ALL_CYCLES[:5]),
    "SLD012": SourceVar("SLQ", (), cycles=CYCLES_2015_ON),
    "SLQ050": SourceVar("SLQ", RF, cycles=ALL_CYCLES[:7]),
    # Smoking
    "SMQ020": SourceVar("SMQ", RF),
    "SMQ040": SourceVar("SMQ", RF),
    "SMD641": SourceVar("SMQ", RF2),
    "SMQ620": SourceVar("SMQ", RF, cycles=EARLY_2005_2010),
    "SMD630": SourceVar("SMQ", RF2, cycles=EARLY_2005_2010),
    "SMQ621": SourceVar("SMQ", RF2, cycles=("2011-2012",)),
    "SMAQUEX2": SourceVar("SMQ"),
    # Alcohol
    "ALQ101": SourceVar("ALQ", RF, cycles=CYCLES_2005_2016),
    "ALQ110": SourceVar("ALQ", RF, cycles=CYCLES_2005_2016),
    "ALQ120Q": SourceVar("ALQ", RF3, cycles=CYCLES_2005_2016),
    "ALQ120U": SourceVar("ALQ", RF, cycles=CYCLES_2005_2016),
    "ALQ111": SourceVar("ALQ", RF, cycles=CYCLES_2017_ON),
    "ALQ121": SourceVar("ALQ", RF2, cycles=CYCLES_2017_ON),
    "ALQ130": SourceVar("ALQ", RF3),
    "ALQ140Q": SourceVar("ALQ", RF3, cycles=EARLY_2005_2010,
                         missing_by_cycle=(("2005-2006", RF4), ("2007-2008", RF4))),
    "ALQ140U": SourceVar("ALQ", RF, cycles=EARLY_2005_2010),
    "ALQ141Q": SourceVar("ALQ", RF3, cycles=("2011-2012", "2013-2014", "2015-2016")),
    "ALQ141U": SourceVar("ALQ", RF, cycles=("2011-2012", "2013-2014", "2015-2016")),
    "ALQ142": SourceVar("ALQ", RF2, cycles=CYCLES_2017_ON),
    # Physical activity
    "PAD200": SourceVar("PAQ", RF, cycles=("2005-2006",)),
    "PAD320": SourceVar("PAQ", RF, cycles=("2005-2006",)),
    "PAQ650": SourceVar("PAQ", RF, cycles=ALL_CYCLES[1:7]),
    "PAQ665": SourceVar("PAQ", RF, cycles=ALL_CYCLES[1:7]),
    "PAD790Q": SourceVar("PAQ", RF4, cycles=("2021-2023",)),
    "PAD810Q": SourceVar("PAQ", RF4, cycles=("2021-2023",)),
    # Body measures
    "BMXBMI": SourceVar("BMX"),
    # Conditions
    "DIQ010": SourceVar("DIQ", RF),
    "MCQ010": SourceVar("MCQ", RF),
    "MCQ035": SourceVar("MCQ", RF),
    "BPQ020": SourceVar("BPQ", RF),
    "MCQ160A": SourceVar("MCQ", RF),
    "MCQ160B": SourceVar("MCQ", RF),
    "MCQ160C": SourceVar("MCQ", RF),
    "MCQ160D": SourceVar("MCQ", RF),
    "MCQ160E": SourceVar("MCQ", RF),
    "MCQ160F": SourceVar("MCQ", RF),
    "MCQ160L": SourceVar("MCQ", RF),
    "MCQ160M": SourceVar("MCQ", RF),
    "MCQ220": SourceVar("MCQ", RF),
    # Insurance, access, food security, self-rated health
    "HIQ011": SourceVar("HIQ", RF),
    "HUQ030": SourceVar("HUQ", RF),
    "HUQ010": SourceVar("HUQ", RF),
    "HUQ090": SourceVar("HUQ", RF),
    "FSDAD": SourceVar("FSQ"),
    # Labs and measured blood pressure (secondary)
    "LBXGH": SourceVar("GHB", (), other_missing=(0,)),
    "LBXTC": SourceVar("TCHOL"),
    "LBXCRP": SourceVar("CRP", cycles=EARLY_2005_2010),
    "LBXHSCRP": SourceVar("HSCRP", cycles=CYCLES_2015_ON),
    "WTPH2YR": SourceVar("GHB", cycles=("2021-2023",)),
    **{f"BPXSY{i}": SourceVar("BPX", cycles=CYCLES_2005_2016) for i in range(1, 5)},
    **{f"BPXDI{i}": SourceVar("BPX", cycles=CYCLES_2005_2016) for i in range(1, 5)},
    **{f"BPXOSY{i}": SourceVar("BPXO", cycles=CYCLES_2017_ON) for i in range(1, 4)},
    **{f"BPXODI{i}": SourceVar("BPXO", cycles=CYCLES_2017_ON) for i in range(1, 4)},
}
# LBXGH 2021-2023 codes 0 as "No Lab Result"; only that cycle lists it.
GHB_NO_RESULT_CYCLES = ("2021-2023",)


@dataclass(frozen=True)
class Feature:
    """One harmonized column in the processed data."""

    name: str
    label: str
    group: str
    status: str
    kind: str                      # binary, categorical, ordinal, continuous, text, weight, id
    sources: dict                  # cycle-range label -> source variables and rule
    comparability: str             # same, minor, concept, not_across_periods, n/a
    notes: tuple = ()
    levels: tuple = ()
    available: tuple = ALL_CYCLES  # cycles where the feature can be non-missing
    min_age_note: str = ""         # who was asked, if not all adults 18+
    mode_2021_note: str = ""


MODE_HOME_OR_PHONE = ("2021-2023: household interview in the home or by telephone "
                      "(CAPI); earlier cycles in the home only.")
MODE_MEC_ACASI = ("2021-2023: self-administered in the MEC (ACASI); earlier cycles "
                  "interviewer-administered in the MEC (CAPI).")

FEATURES = (
    # ------------------------------------------------------------------ ids and design
    Feature("SEQN", "Respondent sequence number", "id", "id", "id",
            {"all": "SEQN"}, "n/a"),
    Feature("cycle", "NHANES cycle", "id", "id", "text", {"all": "manifest"}, "n/a"),
    Feature("period", "Analysis period (earlier, pre_pandemic, recent)", "id", "id", "text",
            {"all": "src/config.py"}, "n/a"),
    Feature("sddsrvyr", "CDC data release number", "design", "design", "id",
            {"all": "SDDSRVYR"}, "n/a"),
    Feature("strata", "Masked variance pseudo-stratum", "design", "design", "id",
            {"all": "SDMVSTRA"}, "n/a",
            notes=("Stratum numbers do not overlap across cycles (checked in tests), so "
                   "they can be used as-is when cycles are pooled.",)),
    Feature("psu", "Masked variance pseudo-PSU (nested in stratum)", "design", "design", "id",
            {"all": "SDMVPSU"}, "n/a"),
    Feature("wt_mec_cycle", "MEC exam weight as released for the cycle", "design", "design",
            "weight", {"2005-2016, 2021-2023": "WTMEC2YR", "2017-2020": "WTMECPRP"}, "n/a",
            notes=("The PHQ-9 is collected in the MEC in every cycle, so MEC weights apply.",)),
    Feature("wt_period", "MEC weight for estimates within one period", "design", "design",
            "weight", {"2005-2016": "WTMEC2YR x 2/12", "2017-2020": "WTMECPRP x 3.2/3.2",
                       "2021-2023": "WTMEC2YR x 2/2"}, "n/a",
            notes=("NHANES weighting tutorial: divide 2-year weights by the number of "
                   "cycles combined.",)),
    Feature("wt_pooled", "MEC weight for estimates pooling all three periods", "design",
            "design", "weight",
            {"2005-2016, 2021-2023": "WTMEC2YR x 2/17.2", "2017-2020": "WTMECPRP x 3.2/17.2"},
            "n/a",
            notes=("NHANES weighting tutorial, example 5: weights are multiplied by the "
                   "share of the combined period each release covers (2 or 3.2 years of "
                   "17.2). NCHS urges caution when combining 2021-2023 with earlier cycles.",)),
    Feature("wt_lab_cycle", "Weight for analyses that use blood analytes", "design",
            "design", "weight",
            {"2005-2020": "same as wt_mec_cycle", "2021-2023": "WTPH2YR (phlebotomy weight)"},
            "n/a",
            notes=("2021-2023 lab files: the phlebotomy weight 'should be used for analyses "
                   "that use variables derived from blood analytes'.",)),
    Feature("wt_lab_period", "Lab weight for estimates within one period", "design",
            "design", "weight", {"all": "wt_lab_cycle x period factor"}, "n/a"),
    # ------------------------------------------------------------------ demographics
    Feature("age", "Age in years at screening (80 = 80 or older)", "demographics", "main",
            "continuous", {"all": "RIDAGEYR"}, "same"),
    Feature("age_band", "Age band", "demographics", "main", "categorical",
            {"all": "RIDAGEYR"}, "same", levels=("18-25", "26-44", "45-64", "65+")),
    Feature("young_adult", "Aged 18 to 25", "demographics", "main", "binary",
            {"all": "RIDAGEYR"}, "same"),
    Feature("age_18_29", "Aged 18 to 29 (robustness cut, CLAUDE.md 7.10)", "demographics",
            "main", "binary", {"all": "RIDAGEYR"}, "same"),
    Feature("sex", "Sex", "demographics", "main", "categorical", {"all": "RIAGENDR"},
            "same", levels=("male", "female")),
    Feature("race_eth", "Race and Hispanic origin (5 groups)", "demographics", "main",
            "categorical", {"all": "RIDRETH1"}, "same",
            levels=("mexican_american", "other_hispanic", "nh_white", "nh_black",
                    "other_or_multi"),
            notes=("2021-2023 had no oversampling by race and Hispanic origin (DEMO_L), so "
                   "minority groups have fewer participants than before.",)),
    Feature("race_eth6", "Race and Hispanic origin with non-Hispanic Asian (6 groups)",
            "demographics", "secondary", "categorical", {"2011-2023": "RIDRETH3"}, "same",
            levels=("mexican_american", "other_hispanic", "nh_white", "nh_black",
                    "nh_asian", "other_or_multi"), available=CYCLES_2011_ON),
    Feature("pir", "Ratio of family income to poverty (5 = 5 or more)", "demographics",
            "main", "continuous", {"all": "INDFMPIR"}, "minor",
            notes=("The CDC label says 'poverty threshold' in 2005-2010 and 'poverty "
                   "guidelines' from 2011; the codes (0 to 4.99, 5 = 5 or more) are the same.",)),
    Feature("pir_band", "Income-to-poverty band (as in NCHS Data Brief 527)", "demographics",
            "main", "categorical", {"all": "INDFMPIR"}, "minor",
            levels=("<1", "1-<2", "2-<4", ">=4")),
    Feature("born_us", "Born in the 50 US states or Washington DC", "demographics",
            "descriptive", "binary", {"2011-2023": "DMDBORN4"}, "same",
            available=CYCLES_2011_ON,
            notes=("Used only in the participant flow, to describe who lacks PHQ-9 answers.",)),
    Feature("educ", "Education (adults 20+)", "demographics", "descriptive", "categorical",
            {"all": "DMDEDUC2"}, "same",
            levels=("less_than_hs", "hs_ged", "some_college", "college_grad"),
            min_age_note="Asked at 20+ only, so missing by design at 18-19."),
    Feature("marital", "Marital status (adults 20+)", "demographics", "descriptive",
            "categorical", {"2005-2016": "DMDMARTL", "2017-2023": "DMDMARTZ"}, "minor",
            levels=("married_or_partner", "widowed_divorced_separated", "never_married"),
            min_age_note="20+ only (14+ in 2005-2006), so missing by design at 18-19.",
            notes=("2017 on releases only three grouped categories; earlier six categories "
                   "are grouped to match.",)),
    Feature("pregnant", "Pregnant at exam (positive lab test)", "demographics",
            "descriptive", "binary", {"all": "RIDEXPRG"}, "minor",
            min_age_note=("Recorded for females 20-44 (8-59 in 2005-2006); males set to 0; "
                          "females outside the range are missing."),
            notes=("Used to set BMI to missing during pregnancy.",)),
    # ------------------------------------------------------------------ outcome
    *(Feature(f"dpq0{i}0", f"PHQ-9 item {i} (0-3; refused or don't know = missing)",
              "outcome", "outcome", "ordinal", {"all": f"DPQ0{i}0"}, "not_across_periods",
              mode_2021_note=MODE_MEC_ACASI) for i in range(1, 10)),
    Feature("phq9_n_valid", "Number of PHQ-9 items with a valid 0-3 answer", "outcome",
            "outcome", "continuous", {"all": "DPQ010-DPQ090"}, "not_across_periods"),
    Feature("phq9", "PHQ-9 total (0-27; all nine items required)", "outcome", "outcome",
            "continuous", {"all": "sum of DPQ010-DPQ090"}, "not_across_periods",
            notes=("DPQ100 is never part of the score.",),
            mode_2021_note=MODE_MEC_ACASI),
    Feature("phq9_ge10", "Positive depression screen (PHQ-9 >= 10): primary outcome",
            "outcome", "outcome", "binary", {"all": "phq9"}, "not_across_periods",
            mode_2021_note=MODE_MEC_ACASI),
    Feature("phq9_ge5", "PHQ-9 >= 5: sensitivity outcome", "outcome", "outcome", "binary",
            {"all": "phq9"}, "not_across_periods", mode_2021_note=MODE_MEC_ACASI),
    Feature("phq7", "Seven-item score without sleep (DPQ030) and tiredness (DPQ040)",
            "outcome", "outcome", "continuous", {"all": "sum of 7 items"},
            "not_across_periods",
            notes=("The matched cutoff is fixed in analysis_plan.md at Checkpoint 3.",)),
    Feature("phq6", "Six-item score, also without appetite (DPQ050); optional check (D16)",
            "outcome", "outcome", "continuous", {"all": "sum of 6 items"},
            "not_across_periods"),
    # ------------------------------------------------------------------ sleep
    Feature("sleep_hours", "Usual sleep on weekdays or workdays, hours (limited to 3-12)",
            "sleep", "main", "continuous",
            {"2005-2014": "SLD010H (asked directly, whole hours, 12 = 12 or more)",
             "2015-2016": "SLD012 (derived from usual 'go to sleep' and wake times, "
                          "rounded to the nearest half hour)",
             "2017-2023": "SLD012 (derived from usual 'fall asleep' and wake times, "
                          "rounded to the nearest half hour; 2 = under 3, 14 = 14 or more)"},
            "not_across_periods",
            notes=("The measurement method changes in 2015, inside the 2005-2016 period, "
                   "and the question wording changes again in 2017. Any comparison of "
                   "sleep, or of sleep associations, across cycles or periods mixes real "
                   "change with these method changes (the same reasoning as for blood "
                   "pressure).",
                   "Values are limited to 3-12 hours because 12 is the top code in "
                   "2005-2014 and 'under 3' is a single code from 2017.",
                   "Caution: the CDC 'English Text' field for SLD012 in 2015-2016 still "
                   "shows the old direct question, but the SLQ_I analytic notes say SLD012 "
                   "'was calculated from questions on usual \u201cfall sleep\u201d and "
                   "\u201cwake up\u201d times' (SLQ300, SLQ310) and 'rounded to the nearest "
                   "half hour'. The notes are followed here."),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("sleep_band", "Sleep band (value as reported; half hours fall to the lower band)",
            "sleep", "main", "categorical", {"all": "sleep_hours"}, "not_across_periods",
            levels=("<6", "6-<7", "7-<9", ">=9"),
            notes=("Rounding rule: bands are applied to the reported value. A half-hour "
                   "value such as 6.5 is in 6-<7, the same as rounding half hours down to "
                   "the whole hour. This matches how a whole-hour answer of 6 is banded.",)),
    Feature("sleep_band_alt", "Sleep band, alternative rule (half hours rounded up)",
            "sleep", "secondary", "categorical", {"all": "sleep_hours"}, "not_across_periods",
            levels=("<6", "6-<7", "7-<9", ">=9"),
            notes=("Pre-stated alternative: 6.5 counts as 7 and 8.5 as 9.",)),
    Feature("sleep_method", "How sleep hours were measured", "sleep", "main", "categorical",
            {"all": "cycle"}, "n/a",
            levels=("asked_whole_hours", "derived_times_v2015", "derived_times_v2017")),
    Feature("trouble_sleep_dr", "Ever told a doctor about trouble sleeping (SLQ050)",
            "sleep", "dev_only", "binary", {"2005-2020": "SLQ050"}, "same",
            available=ALL_CYCLES[:7],
            notes=("Not asked in 2021-2023, so in the recent period the sleep ablation can "
                   "only use sleep hours.",)),
    # ------------------------------------------------------------------ smoking
    Feature("smoke_status", "Cigarette smoking status", "smoking", "main", "categorical",
            {"adults (20+ in 2005-2012, 18+ from 2013)":
                 "never: SMQ020=2; former: SMQ020=1 and SMQ040=3; current: SMQ020=1 and "
                 "SMQ040 in (1, 2)",
             "18-19 in 2011-2012 (youth ACASI)":
                 "SMQ621 (lifetime cigarettes) and SMD641 (days smoked, past 30)",
             "18-19 in 2005-2010 (youth ACASI)":
                 "current: SMD641 >= 1; never: SMQ620=2; otherwise missing"},
            "minor", levels=("never", "former", "current"),
            min_age_note=("18-19 year olds in 2005-2012 answered youth questions by ACASI "
                          "in the MEC, not the adult household interview."),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("smoke_current", "Current cigarette smoking", "smoking", "main", "binary",
            {"all": "smoke_status == current"}, "minor",
            notes=("For 18-19 year olds in 2005-2010 'current' means any smoking in the past "
                   "30 days, with no 100-cigarette rule. In 2011-2012, 36 of 72 18-19 year "
                   "olds who smoked in the past 30 days had smoked 100 or more cigarettes, so "
                   "this definition is broader.",)),
    Feature("smoke_def", "Which smoking definition applies", "smoking", "main", "categorical",
            {"all": "age and cycle"}, "n/a",
            levels=("adult", "youth_100plus", "youth_past30")),
    # ------------------------------------------------------------------ alcohol
    Feature("alc_freq", "Drinking frequency, past 12 months", "alcohol", "main",
            "categorical",
            {"2005-2016": "ALQ101, ALQ110, ALQ120Q x ALQ120U (days per year)",
             "2017-2023": "ALQ111, ALQ121 (frequency categories)"},
            "minor", levels=("none", "lt_monthly", "monthly", "weekly_plus"),
            min_age_note="Adult questions asked at 20+ in 2005-2010 and 18+ from 2011.",
            notes=("2005-2016: people with fewer than 12 drinks in their life are not asked "
                   "about the past year and are coded 'none'. From 2017, everyone who ever "
                   "had a drink is asked.",
                   "Bins: none = 0 days; lt_monthly = 1-11 days a year; monthly = 12-51; "
                   "weekly_plus = 52 or more. The 2017-2023 categories map exactly."),
            mode_2021_note=MODE_MEC_ACASI.replace("PHQ", "alcohol")),
    Feature("alc_drinks_day", "Average drinks on drinking days (0 for non-drinkers, 15 = 15+)",
            "alcohol", "main", "continuous", {"all": "ALQ130"}, "minor",
            min_age_note="Adult questions asked at 20+ in 2005-2010 and 18+ from 2011.",
            notes=("Limited to 15 because 15 is the top code from 2015.",),
            mode_2021_note=MODE_MEC_ACASI),
    Feature("alc_binge_monthly", "Heavy drinking day at least monthly, past 12 months",
            "alcohol", "secondary", "binary",
            {"2005-2010": "ALQ140Q x ALQ140U (5+ drinks, both sexes)",
             "2011-2016": "ALQ141Q x ALQ141U (4+ women, 5+ men)",
             "2017-2023": "ALQ142 (4+ women, 5+ men)"},
            "not_across_periods",
            notes=("The threshold changes in 2011. Use only within 2011-2023 unless a "
                   "decision says otherwise.",),
            min_age_note="Adult questions asked at 20+ in 2005-2010 and 18+ from 2011."),
    Feature("alc_binge_def", "Which heavy drinking threshold applies", "alcohol", "secondary",
            "categorical", {"all": "cycle"}, "n/a", levels=("5plus_all", "4f_5m")),
    # ------------------------------------------------------------------ physical activity
    Feature("pa_ltpa_any", "Any moderate or vigorous leisure-time physical activity",
            "physical_activity", "main", "binary",
            {"2005-2006": "PAD200 or PAD320 = yes (past 30 days, leisure or school, 10+ min)",
             "2007-2020": "PAQ650 or PAQ665 = yes (recreational, 10+ min; 'in a typical "
                          "week' from 2013)",
             "2021-2023": "PAD790Q > 0 or PAD810Q > 0 (leisure-time frequency, no minimum "
                          "duration)"},
            "concept",
            notes=("Three different instruments. The concept (any leisure-time moderate or "
                   "vigorous activity) is the same, the wording and reference period are "
                   "not.",
                   "2005-2006 code 3 ('unable to do activity') is coded as no."),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("pa_instrument", "Physical activity questionnaire version", "physical_activity",
            "main", "categorical", {"all": "cycle"}, "n/a",
            levels=("paq_2005", "gpaq_2007", "ltpa_2021")),
    # ------------------------------------------------------------------ body measures
    Feature("bmi", "Body mass index, kg/m2 (missing if pregnant at exam)", "body", "main",
            "continuous", {"all": "BMXBMI"}, "same",
            notes=("Pregnancy status is only known for females 20-44 (8-59 in 2005-2006), so "
                   "pregnant 18-19 year olds cannot be excluded after 2005-2006.",)),
    Feature("bmi_cat", "BMI category", "body", "main", "categorical", {"all": "bmi"}, "same",
            levels=("under", "healthy", "over", "obese")),
    # ------------------------------------------------------------------ conditions
    Feature("diabetes", "Doctor told diabetes (borderline = no)", "conditions", "main",
            "binary", {"all": "DIQ010"}, "same", mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("asthma_current", "Current asthma (ever told and still has)", "conditions",
            "main", "binary", {"all": "MCQ010, MCQ035"}, "same",
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("hypertension_sr", "Doctor told high blood pressure (self-report)", "conditions",
            "main", "binary", {"all": "BPQ020"}, "same",
            min_age_note="Asked at 16+ in every cycle.",
            notes=("Replaces measured blood pressure in the main model (decision D33).",),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("chronic_count_20plus",
            "Count of 9 doctor-told conditions (adults 20+): arthritis, heart failure, "
            "coronary heart disease, angina, heart attack, stroke, liver condition, thyroid "
            "problem, cancer", "conditions", "secondary", "continuous",
            {"all": "MCQ160A-F, MCQ160L, MCQ160M, MCQ220"}, "minor",
            min_age_note="Asked at 20+ only, so missing by design at 18-19.",
            notes=("COPD, emphysema and chronic bronchitis are left out because their "
                   "questions change (MCQ160G/K to MCQ160O and MCQ160P).",
                   "Missing if any of the nine is missing."),
            mode_2021_note=MODE_HOME_OR_PHONE),
    # ------------------------------------------------------------------ access, insurance, food
    Feature("insured", "Covered by health insurance", "access", "main", "binary",
            {"all": "HIQ011"}, "same", mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("routine_care", "Has a routine place for health care", "access", "main",
            "binary", {"all": "HUQ030 (1 or 3 = yes, 2 = no)"}, "same",
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("food_sec_adult", "Adult food security, past 12 months (ordered)",
            "food_security", "main", "categorical", {"all": "FSDAD"}, "minor",
            levels=("full", "marginal", "low", "very_low"),
            notes=("FSDAD comes from the 10 adult items in every cycle. FSQ_L asks users to "
                   "compare 2021-2023 with earlier cycles with caution because the "
                   "household items about children were dropped.",),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("food_insecure", "Low or very low adult food security", "food_security", "main",
            "binary", {"all": "FSDAD in (3, 4)"}, "minor"),
    # ------------------------------------------------------------------ secondary and excluded
    Feature("srh", "Self-rated general health (1 excellent to 5 poor)", "health", "secondary",
            "ordinal", {"all": "HUQ010"}, "same",
            notes=("Only for the secondary ablation in CLAUDE.md 7.6; it overlaps with how "
                   "people feel, including mood, so it stays out of the main model.",),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("srh_fair_poor", "Self-rated health fair or poor", "health", "secondary",
            "binary", {"all": "HUQ010 in (4, 5)"}, "same"),
    Feature("mh_prof_12m", "Saw or talked to a mental health professional, past 12 months",
            "health", "excluded", "binary", {"all": "HUQ090"}, "minor",
            notes=("Never a model feature: it is a consequence of symptoms and treatment.",
                   "Wording changes in 2021-2023 to 'receive counseling or therapy from a "
                   "mental health professional'."),
            mode_2021_note=MODE_HOME_OR_PHONE),
    Feature("hba1c", "Glycohemoglobin, %", "labs", "secondary", "continuous",
            {"all": "LBXGH (2021-2023: 0 = no lab result, set missing)"}, "minor",
            notes=("2021-2023 requires the phlebotomy weight (wt_lab_cycle).",)),
    Feature("tchol", "Total cholesterol, mg/dL", "labs", "secondary", "continuous",
            {"all": "LBXTC"}, "minor",
            notes=("2021-2023 requires the phlebotomy weight (wt_lab_cycle).",)),
    Feature("hscrp_mgl", "High-sensitivity C-reactive protein, mg/L", "labs", "secondary",
            "continuous", {"2015-2023": "LBXHSCRP"}, "minor", available=CYCLES_2015_ON,
            notes=("Not measured in 2011-2014. Never pooled with crp_2005_mgl.",)),
    Feature("crp_2005_mgl", "C-reactive protein, 2005-2010 assay, mg/L (LBXCRP x 10)",
            "labs", "secondary", "continuous", {"2005-2010": "LBXCRP (mg/dL) x 10"},
            "not_across_periods", available=EARLY_2005_2010,
            notes=("Different assay and detection limit from hs-CRP. Kept separate.",)),
    Feature("sbp_mean", "Mean systolic blood pressure, mmHg (valid readings)", "bp",
            "secondary", "continuous",
            {"2005-2016": "BPXSY1-4 (auscultatory, mercury)",
             "2017-2023": "BPXOSY1-3 (oscillometric)"}, "not_across_periods",
            notes=("Method changes at the 2017 period boundary. Use within a period only, "
                   "never across periods or in the transfer model (decision D33).",)),
    Feature("dbp_mean", "Mean diastolic blood pressure, mmHg (valid readings, 0 excluded)",
            "bp", "secondary", "continuous",
            {"2005-2016": "BPXDI1-4 (auscultatory)", "2017-2023": "BPXODI1-3 (oscillometric)"},
            "not_across_periods",
            notes=("A diastolic reading of 0 is treated as not valid.",)),
    Feature("bp_method", "Blood pressure method", "bp", "secondary", "categorical",
            {"all": "cycle"}, "n/a", levels=("auscultatory", "oscillometric")),
)

FEATURES_BY_NAME = {f.name: f for f in FEATURES}
MAIN_FEATURES = tuple(f.name for f in FEATURES if f.status == "main")

# Columns that must never be model features (CLAUDE.md 5.2 and 6.3).
NEVER_FEATURES = ("DPQ100", "mh_prof_12m") + tuple(f"dpq0{i}0" for i in range(1, 10))

# The main model's substantive predictors (excludes ids, design and the helper
# columns that only say which definition applies).
MAIN_PREDICTORS = (
    "age", "sex", "race_eth", "pir",
    "sleep_hours", "smoke_current", "alc_freq", "alc_drinks_day", "pa_ltpa_any",
    "bmi", "diabetes", "asthma_current", "hypertension_sr", "insured", "routine_care",
    "food_sec_adult",
)
