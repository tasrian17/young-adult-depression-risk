"""Recode and merge NHANES components into one harmonized table per period.

For each cycle, the base sample is every participant examined in the MEC
(``RIDSTATR = 2``) aged 18 or older. Every examined adult has a DPQ record
(checked by ``src/flow.py``); people who did not answer the screener have a
record with all items blank. Component files are merged on ``SEQN``.

Each harmonized feature is built by one function below and comes with a
reason for every missing value:

``observed``          a value is present
``refused``           the participant refused (code 7, 77, ...)
``dont_know``         the participant did not know
``not_asked_age``     the question was not asked at this age (codebook target)
``not_asked_cycle``   the question does not exist in this cycle
``not_applicable``    deliberately not defined (for example BMI in pregnancy)
``no_record``         no row for this participant in the component file
``not_comparable``    answered, but the answers cannot be mapped to the
                      harmonized definition (18-19 year olds in 2005-2010 who
                      tried cigarettes but did not smoke in the past 30 days:
                      former smoker or experimenter cannot be told apart)
``missing``           blank for another reason (skip, not done, invalid)

Outputs (``python -m src.harmonize``):

- ``data/processed/nhanes_<period>.parquet``: harmonized features.
- ``data/processed/nhanes_<period>_missing_reasons.parquet``: one column per
  feature with the reason for each value.

The feature definitions are documented in ``src/harmonize_spec.py``.
"""

import sys

import numpy as np
import pandas as pd

from src import codebook, config, nhanes_io, scoring, weights
from src.harmonize_spec import (FEATURES, FEATURES_BY_NAME, GHB_NO_RESULT_CYCLES,
                                SOURCE_VARS)

COMPONENTS = ("DEMO", "DPQ", "SLQ", "SMQ", "ALQ", "PAQ", "BMX", "DIQ", "MCQ", "BPQ",
              "HIQ", "HUQ", "FSQ", "GHB", "TCHOL", "CRP", "HSCRP", "BPX", "BPXO")

YOUNG_ADULT_AGES = (18, 25)


# --------------------------------------------------------------------------
# Loading and the codebook age targets
# --------------------------------------------------------------------------

def load_cycle(cycle: str) -> pd.DataFrame:
    """Return examined adults (18+) for a cycle with all components merged.

    Adds a boolean column ``_in_<COMPONENT>`` saying whether the participant
    has a row in each component file. A column that appears in more than one
    file (for example ``WTPH2YR`` in every 2021-2023 lab file) is taken from
    the first file only.
    """
    demo = nhanes_io.load(cycle, "DEMO")
    base = demo[(demo["RIDSTATR"] == 2) & (demo["RIDAGEYR"] >= 18)].copy()
    base["_in_DEMO"] = True
    for comp in COMPONENTS[1:]:
        data = nhanes_io.load(cycle, comp)
        if data is None:
            base[f"_in_{comp}"] = False
            continue
        new_cols = ["SEQN"] + [c for c in data.columns if c not in base.columns]
        part = data[new_cols].copy()
        part[f"_in_{comp}"] = True
        base = base.merge(part, on="SEQN", how="left", validate="one_to_one")
        base[f"_in_{comp}"] = base[f"_in_{comp}"].fillna(False).astype(bool)
    base = base.reset_index(drop=True)
    base.attrs["cycle"] = cycle
    return base


_TARGETS = None


def target_min_age(cycle: str, var: str):
    """Return the youngest target age the CDC codebook gives for a variable, or None."""
    global _TARGETS
    if _TARGETS is None:
        v = codebook.load("variables")
        v["VAR"] = v["variable"].str.upper()
        _TARGETS = v.groupby(["cycle", "VAR"])["target_min_age"].min().to_dict()
    value = _TARGETS.get((cycle, var.upper()))
    return None if value is None or pd.isna(value) else int(value)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def col(df: pd.DataFrame, var: str) -> pd.Series:
    """Return a raw column, or an all-missing column if it is not in this cycle."""
    if var in df.columns:
        return pd.to_numeric(df[var], errors="coerce")
    return pd.Series(np.nan, index=df.index)


def base_reasons(df: pd.DataFrame, cycle: str, var: str) -> pd.Series:
    """Return the missing-value reason for one raw variable."""
    src = SOURCE_VARS[var]
    reason = pd.Series("observed", index=df.index, dtype=object)
    if var not in df.columns:
        reason[:] = "not_asked_cycle"
        return reason
    raw = col(df, var)
    reason[raw.isna()] = "missing"
    codes = src.missing_in(cycle)
    if len(codes) == 2:
        reason[raw == codes[0]] = "refused"
        reason[raw == codes[1]] = "dont_know"
    for code in src.other_missing:
        reason[raw == code] = "missing"
    in_comp = df.get(f"_in_{src.component}", pd.Series(True, index=df.index))
    reason[~in_comp.astype(bool)] = "no_record"
    min_age = target_min_age(cycle, var)
    if min_age is not None:
        reason[(df["RIDAGEYR"] < min_age) & raw.isna()] = "not_asked_age"
    return reason


def valid(df: pd.DataFrame, var: str) -> pd.Series:
    """Return a raw column with refused, don't know and other missing codes set to NaN.

    The cycle is read from ``df.attrs["cycle"]`` (set by ``load_cycle``) because
    a few variables use different codes in different cycles.
    """
    raw = col(df, var)
    src = SOURCE_VARS[var]
    return raw.mask(raw.isin(src.missing_in(df.attrs["cycle"]) + src.other_missing))


def finish(values: pd.Series, reason: pd.Series):
    """Make reasons consistent with values: observed only where a value exists."""
    reason = reason.copy()
    reason[values.notna()] = "observed"
    reason[values.isna() & (reason == "observed")] = "missing"
    return values, reason


def yes_no(df, cycle, var):
    """Code 1 = yes, 2 = no; anything else missing."""
    v = valid(df, var)
    out = v.map({1: 1.0, 2: 0.0})
    return finish(out, base_reasons(df, cycle, var))


def first_reason(*reasons: pd.Series) -> pd.Series:
    """Combine reasons from several variables: the first non-observed reason wins."""
    out = reasons[0].copy()
    for r in reasons[1:]:
        out = out.where(out != "observed", r)
    return out


# --------------------------------------------------------------------------
# Feature builders. Each takes (df, cycle) and returns (values, reasons).
# --------------------------------------------------------------------------

def f_age_band(df, cycle):
    age = df["RIDAGEYR"]
    out = pd.cut(age, [17, 25, 44, 64, 200], labels=["18-25", "26-44", "45-64", "65+"])
    return finish(out.astype(object), base_reasons(df, cycle, "RIDAGEYR"))


def f_sex(df, cycle):
    out = col(df, "RIAGENDR").map({1: "male", 2: "female"})
    return finish(out, base_reasons(df, cycle, "RIAGENDR"))


RACE5 = {1: "mexican_american", 2: "other_hispanic", 3: "nh_white", 4: "nh_black",
         5: "other_or_multi"}
RACE6 = {1: "mexican_american", 2: "other_hispanic", 3: "nh_white", 4: "nh_black",
         6: "nh_asian", 7: "other_or_multi"}


def f_race_eth(df, cycle):
    return finish(col(df, "RIDRETH1").map(RACE5), base_reasons(df, cycle, "RIDRETH1"))


def f_race_eth6(df, cycle):
    return finish(col(df, "RIDRETH3").map(RACE6), base_reasons(df, cycle, "RIDRETH3"))


def f_pir(df, cycle):
    return finish(col(df, "INDFMPIR"), base_reasons(df, cycle, "INDFMPIR"))


def pir_band(pir: pd.Series) -> pd.Series:
    """Band the income-to-poverty ratio as in NCHS Data Brief 527."""
    out = pd.cut(pir, [-np.inf, 1, 2, 4, np.inf], right=False,
                 labels=["<1", "1-<2", "2-<4", ">=4"])
    return out.astype(object).where(pir.notna())


def f_pir_band(df, cycle):
    return finish(pir_band(col(df, "INDFMPIR")), base_reasons(df, cycle, "INDFMPIR"))


def f_born_us(df, cycle):
    v = valid(df, "DMDBORN4")
    return finish(v.map({1: 1.0, 2: 0.0}), base_reasons(df, cycle, "DMDBORN4"))


EDUC = {1: "less_than_hs", 2: "less_than_hs", 3: "hs_ged", 4: "some_college",
        5: "college_grad"}


def f_educ(df, cycle):
    return finish(valid(df, "DMDEDUC2").map(EDUC), base_reasons(df, cycle, "DMDEDUC2"))


def f_marital(df, cycle):
    if "DMDMARTZ" in df.columns:
        v = valid(df, "DMDMARTZ").map({1: "married_or_partner",
                                       2: "widowed_divorced_separated", 3: "never_married"})
        return finish(v, base_reasons(df, cycle, "DMDMARTZ"))
    v = valid(df, "DMDMARTL").map({1: "married_or_partner", 6: "married_or_partner",
                                   2: "widowed_divorced_separated",
                                   3: "widowed_divorced_separated",
                                   4: "widowed_divorced_separated", 5: "never_married"})
    return finish(v, base_reasons(df, cycle, "DMDMARTL"))


def f_pregnant(df, cycle):
    raw = col(df, "RIDEXPRG")
    out = raw.map({1: 1.0, 2: 0.0})
    out[col(df, "RIAGENDR") == 1] = 0.0
    reason = base_reasons(df, cycle, "RIDEXPRG")
    reason[raw == 3] = "dont_know"           # "cannot ascertain"
    # Females outside the codebook target range were not assessed.
    min_age = target_min_age(cycle, "RIDEXPRG")
    v = codebook.load("variables")
    row = v[(v["cycle"] == cycle) & (v["variable"].str.upper() == "RIDEXPRG")]
    max_age = int(row["target_max_age"].max())
    outside = (df["RIDAGEYR"] < min_age) | (df["RIDAGEYR"] > max_age)
    reason[outside & raw.isna()] = "not_asked_age"
    return finish(out, reason)


# ---- outcome

def outcome_columns(df, cycle):
    """Return the cleaned PHQ items, scores and positive-screen flags with reasons."""
    items = scoring.clean_items(df, scoring.PHQ9_ITEMS)
    values, reasons = {}, {}
    item_reasons = {}
    for item in scoring.PHQ9_ITEMS:
        name = item.lower()
        r = base_reasons(df, cycle, item)
        values[name], reasons[name] = finish(items[item], r)
        item_reasons[item] = reasons[name]
    values["phq9_n_valid"] = items.notna().sum(axis=1).astype(float)
    reasons["phq9_n_valid"] = pd.Series("observed", index=df.index, dtype=object)
    all_items = first_reason(*item_reasons.values())
    for name, item_set in (("phq9", scoring.PHQ9_ITEMS), ("phq7", scoring.PHQ7_ITEMS),
                           ("phq6", scoring.PHQ6_ITEMS)):
        total = scoring.total_score(df, item_set)
        values[name], reasons[name] = finish(total, first_reason(
            *(item_reasons[i] for i in item_set)))
    for name, cut in (("phq9_ge10", scoring.PRIMARY_CUTOFF),
                      ("phq9_ge5", scoring.SENSITIVITY_CUTOFF)):
        values[name], reasons[name] = finish(scoring.screen_positive(values["phq9"], cut),
                                             all_items)
    return values, reasons


# ---- sleep

SLEEP_MIN, SLEEP_MAX = 3.0, 12.0
SLEEP_BANDS = ("<6", "6-<7", "7-<9", ">=9")


def sleep_band(hours: pd.Series, round_half_up: bool = False) -> pd.Series:
    """Band sleep hours into <6, 6-<7, 7-<9 and >=9.

    Rounding rule (primary): the band is applied to the reported value, so a
    half-hour value such as 6.5 falls in 6-<7. This is the same as rounding
    half hours down to the whole hour, and it bands a whole-hour answer of 6
    the same way. The pre-stated alternative (``round_half_up=True``) first
    rounds x.5 up, so 6.5 counts as 7 and 8.5 as 9.
    """
    h = hours.astype(float)
    if round_half_up:
        h = np.floor(h + 0.5)
    out = pd.cut(h, [-np.inf, 6, 7, 9, np.inf], right=False, labels=list(SLEEP_BANDS))
    return out.astype(object).where(hours.notna())


def sleep_method(cycle: str) -> str:
    """Return how sleep hours were measured in a cycle (from the CDC notes)."""
    if cycle in ("2005-2006", "2007-2008", "2009-2010", "2011-2012", "2013-2014"):
        return "asked_whole_hours"
    if cycle == "2015-2016":
        return "derived_times_v2015"
    return "derived_times_v2017"


def f_sleep_hours(df, cycle):
    var = "SLD010H" if "SLD010H" in df.columns else "SLD012"
    raw = valid(df, var)
    out = raw.clip(lower=SLEEP_MIN, upper=SLEEP_MAX)
    return finish(out, base_reasons(df, cycle, var))


def f_trouble_sleep(df, cycle):
    if "SLQ050" not in df.columns:
        r = pd.Series("not_asked_cycle", index=df.index, dtype=object)
        return pd.Series(np.nan, index=df.index), r
    return yes_no(df, cycle, "SLQ050")


# ---- smoking

def smoking_columns(df, cycle):
    """Return smoke_status, smoke_current and smoke_def with reasons.

    Adults answered SMQ020 (100 cigarettes in life) and SMQ040 (smoke now).
    In 2005-2012, 18-19 year olds answered youth questions by ACASI instead:
    SMQ620 (ever tried, 2005-2010) or SMQ621 (lifetime cigarettes, 2011-2012),
    then SMD630 and SMD641 (days smoked in the past 30).
    """
    n = len(df)
    status = pd.Series(np.nan, index=df.index, dtype=object)
    sdef = pd.Series(np.nan, index=df.index, dtype=object)
    reason = pd.Series("missing", index=df.index, dtype=object)
    in_smq = df["_in_SMQ"].astype(bool)
    reason[~in_smq] = "no_record"

    youth = col(df, "SMAQUEX2") == 2
    adult = ~youth & in_smq

    # Adult path.
    s020, s040 = valid(df, "SMQ020"), valid(df, "SMQ040")
    a_status = pd.Series(np.nan, index=df.index, dtype=object)
    a_status[s020 == 2] = "never"
    a_status[(s020 == 1) & (s040 == 3)] = "former"
    a_status[(s020 == 1) & s040.isin([1, 2])] = "current"
    status[adult] = a_status[adult]
    sdef[adult] = "adult"
    r_adult = first_reason(base_reasons(df, cycle, "SMQ020"),
                           base_reasons(df, cycle, "SMQ040").where(s020 == 1, "observed"))
    reason[adult] = r_adult[adult]

    # Youth path, 2011-2012: SMQ621 lifetime cigarettes, SMD641 past 30 days.
    if "SMQ621" in df.columns:
        q621, d641 = valid(df, "SMQ621"), valid(df, "SMD641")
        y = pd.Series(np.nan, index=df.index, dtype=object)
        y[q621.between(1, 7)] = "never"                      # under 100 cigarettes
        y[(q621 == 8) & (d641 == 0)] = "former"
        y[(q621 == 8) & (d641 >= 1)] = "current"
        status[youth] = y[youth]
        sdef[youth] = "youth_100plus"
        reason[youth] = first_reason(base_reasons(df, cycle, "SMQ621"),
                                     base_reasons(df, cycle, "SMD641").where(q621 == 8,
                                                                             "observed"))[youth]
    # Youth path, 2005-2010: SMQ620 ever tried, SMD630 age of first whole
    # cigarette (55 = never smoked a whole one), SMD641 past 30 days.
    elif "SMQ620" in df.columns:
        q620, d630, d641 = valid(df, "SMQ620"), col(df, "SMD630"), valid(df, "SMD641")
        y = pd.Series(np.nan, index=df.index, dtype=object)
        y[q620 == 2] = "never"
        y[(q620 == 1) & (d630 == 55)] = "never"              # never a whole cigarette
        y[(q620 == 1) & (d641 >= 1)] = "current"
        # Tried but did not smoke in the past 30 days: former versus experimenter
        # cannot be told apart without a lifetime count, so left missing.
        status[youth] = y[youth]
        sdef[youth] = "youth_past30"
        r = base_reasons(df, cycle, "SMQ620")
        tried_not_current = (q620 == 1) & (d641 == 0)
        r[tried_not_current] = "not_comparable"
        reason[youth] = r[youth]

    status, reason = finish(status, reason)
    current = status.map({"current": 1.0, "former": 0.0, "never": 0.0})
    cur_reason = reason.copy()
    if "SMQ620" in df.columns:
        # For the binary flag, tried-but-not-in-past-30-days youth are not current.
        q620, d641 = valid(df, "SMQ620"), valid(df, "SMD641")
        tnc = youth & (q620 == 1) & (d641 == 0)
        current[tnc] = 0.0
    current, cur_reason = finish(current, cur_reason)
    sdef_reason = pd.Series("observed", index=df.index, dtype=object)
    sdef, sdef_reason = finish(sdef, sdef_reason)
    return ({"smoke_status": status, "smoke_current": current, "smoke_def": sdef},
            {"smoke_status": reason, "smoke_current": cur_reason, "smoke_def": sdef_reason})


# ---- alcohol

UNIT_PER_YEAR = {1: 52.0, 2: 12.0, 3: 1.0}       # week, month, year
ALQ121_DAYS = {0: 0.0, 1: 365.0, 2: 300.0, 3: 182.0, 4: 104.0, 5: 52.0, 6: 30.0,
               7: 12.0, 8: 9.0, 9: 4.5, 10: 1.5}
# The day counts for ALQ121 categories only need to land in the right bin
# (none, 1-11, 12-51, 52+); each maps unambiguously, see alc_freq_bins().


def alc_freq_bins(days_per_year: pd.Series) -> pd.Series:
    """Bin drinking days per year into none, lt_monthly, monthly, weekly_plus."""
    out = pd.cut(days_per_year, [-np.inf, 0.5, 12, 52, np.inf], right=False,
                 labels=["none", "lt_monthly", "monthly", "weekly_plus"])
    return out.astype(object).where(days_per_year.notna())


def alcohol_days(df, cycle):
    """Return drinking days in the past 12 months and the reasons for missing values."""
    if "ALQ121" in df.columns:
        ever, freq = valid(df, "ALQ111"), valid(df, "ALQ121")
        days = freq.map(ALQ121_DAYS)
        days[ever == 2] = 0.0
        reason = first_reason(base_reasons(df, cycle, "ALQ111"),
                              base_reasons(df, cycle, "ALQ121").where(ever == 1, "observed"))
        return days, reason
    q101, q110 = valid(df, "ALQ101"), valid(df, "ALQ110")
    q, u = valid(df, "ALQ120Q"), valid(df, "ALQ120U")
    days = q * u.map(UNIT_PER_YEAR)
    days[q == 0] = 0.0
    days[(q101 == 2) & (q110 == 2)] = 0.0       # fewer than 12 drinks in life
    asked_freq = (q101 == 1) | (q110 == 1)
    reason = first_reason(
        base_reasons(df, cycle, "ALQ101"),
        base_reasons(df, cycle, "ALQ110").where(q101 == 2, "observed"),
        base_reasons(df, cycle, "ALQ120Q").where(asked_freq, "observed"),
        base_reasons(df, cycle, "ALQ120U").where(asked_freq & (q > 0), "observed"))
    return days, reason


def alcohol_columns(df, cycle):
    days, reason = alcohol_days(df, cycle)
    freq, freq_r = finish(alc_freq_bins(days), reason)
    drinks = valid(df, "ALQ130").clip(upper=15)
    drinks[days == 0] = 0.0
    dr_reason = first_reason(reason, base_reasons(df, cycle, "ALQ130").where(days > 0,
                                                                             "observed"))
    drinks, dr_reason = finish(drinks, dr_reason)

    # Heavy drinking days, at least monthly (12+ days a year).
    if "ALQ142" in df.columns:
        heavy_days = valid(df, "ALQ142").map(ALQ121_DAYS)
        hd_var, bdef = "ALQ142", "4f_5m"
        hd_reason = base_reasons(df, cycle, "ALQ142")
    else:
        qv, uv = ("ALQ141Q", "ALQ141U") if "ALQ141Q" in df.columns else ("ALQ140Q", "ALQ140U")
        bdef = "4f_5m" if qv == "ALQ141Q" else "5plus_all"
        hq, hu = valid(df, qv), valid(df, uv)
        heavy_days = hq * hu.map(UNIT_PER_YEAR)
        heavy_days[hq == 0] = 0.0
        hd_reason = first_reason(base_reasons(df, cycle, qv),
                                 base_reasons(df, cycle, uv).where(hq > 0, "observed"))
    heavy_days[days == 0] = 0.0
    binge = (heavy_days >= 12).astype(float).where(heavy_days.notna())
    b_reason = first_reason(reason, hd_reason.where(days > 0, "observed"))
    binge, b_reason = finish(binge, b_reason)
    bdef_s = pd.Series(bdef, index=df.index, dtype=object)
    return ({"alc_freq": freq, "alc_drinks_day": drinks, "alc_binge_monthly": binge,
             "alc_binge_def": bdef_s},
            {"alc_freq": freq_r, "alc_drinks_day": dr_reason, "alc_binge_monthly": b_reason,
             "alc_binge_def": pd.Series("observed", index=df.index, dtype=object)})


# ---- physical activity

def f_pa_ltpa_any(df, cycle):
    if "PAD790Q" in df.columns:
        mod, vig = valid(df, "PAD790Q"), valid(df, "PAD810Q")
        out = ((mod > 0) | (vig > 0)).astype(float)
        out[(mod.isna() & ~(vig > 0)) | (vig.isna() & ~(mod > 0))] = np.nan
        reason = first_reason(base_reasons(df, cycle, "PAD790Q"),
                              base_reasons(df, cycle, "PAD810Q"))
        return finish(out, reason)
    a, b = ("PAD200", "PAD320") if "PAD200" in df.columns else ("PAQ650", "PAQ665")
    va, vb = valid(df, a), valid(df, b)
    yes_a, yes_b = va == 1, vb == 1
    no_a, no_b = va.isin([2, 3]), vb.isin([2, 3])       # 3 = unable to do activity
    out = pd.Series(np.nan, index=df.index)
    out[yes_a | yes_b] = 1.0
    out[no_a & no_b] = 0.0
    reason = first_reason(base_reasons(df, cycle, a), base_reasons(df, cycle, b))
    return finish(out, reason)


def pa_instrument(cycle: str) -> str:
    if cycle == "2005-2006":
        return "paq_2005"
    if cycle == "2021-2023":
        return "ltpa_2021"
    return "gpaq_2007"


# ---- body measures

def f_bmi(df, cycle, pregnant):
    out = col(df, "BMXBMI")
    reason = base_reasons(df, cycle, "BMXBMI")
    out[pregnant == 1] = np.nan
    reason[pregnant == 1] = "not_applicable"
    return finish(out, reason)


def bmi_cat(bmi: pd.Series) -> pd.Series:
    out = pd.cut(bmi, [-np.inf, 18.5, 25, 30, np.inf], right=False,
                 labels=["under", "healthy", "over", "obese"])
    return out.astype(object).where(bmi.notna())


# ---- conditions

def f_diabetes(df, cycle):
    v = valid(df, "DIQ010")
    return finish(v.map({1: 1.0, 2: 0.0, 3: 0.0}), base_reasons(df, cycle, "DIQ010"))


def f_asthma(df, cycle):
    ever, still = valid(df, "MCQ010"), valid(df, "MCQ035")
    out = pd.Series(np.nan, index=df.index)
    out[ever == 2] = 0.0
    out[(ever == 1) & (still == 2)] = 0.0
    out[(ever == 1) & (still == 1)] = 1.0
    reason = first_reason(base_reasons(df, cycle, "MCQ010"),
                          base_reasons(df, cycle, "MCQ035").where(ever == 1, "observed"))
    return finish(out, reason)


CHRONIC_VARS = ("MCQ160A", "MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F",
                "MCQ160L", "MCQ160M", "MCQ220")


def f_chronic_count(df, cycle):
    parts = [valid(df, v).map({1: 1.0, 2: 0.0}) for v in CHRONIC_VARS]
    out = pd.concat(parts, axis=1).sum(axis=1, min_count=len(parts))
    out[pd.concat(parts, axis=1).isna().any(axis=1)] = np.nan
    reason = first_reason(*(base_reasons(df, cycle, v) for v in CHRONIC_VARS))
    return finish(out, reason)


# ---- access, food, health

def f_routine_care(df, cycle):
    v = valid(df, "HUQ030")
    return finish(v.map({1: 1.0, 3: 1.0, 2: 0.0}), base_reasons(df, cycle, "HUQ030"))


FOOD = {1: "full", 2: "marginal", 3: "low", 4: "very_low"}


def f_food_sec(df, cycle):
    return finish(col(df, "FSDAD").map(FOOD), base_reasons(df, cycle, "FSDAD"))


def f_food_insecure(df, cycle):
    v = col(df, "FSDAD")
    return finish(v.map({1: 0.0, 2: 0.0, 3: 1.0, 4: 1.0}), base_reasons(df, cycle, "FSDAD"))


def f_srh(df, cycle):
    v = valid(df, "HUQ010")
    return finish(v.where(v.between(1, 5)), base_reasons(df, cycle, "HUQ010"))


# ---- labs and measured blood pressure

def f_lab(df, cycle, var, factor=1.0):
    if var not in df.columns:
        r = pd.Series("not_asked_cycle", index=df.index, dtype=object)
        return pd.Series(np.nan, index=df.index), r
    out = col(df, var)
    if var == "LBXGH" and cycle in GHB_NO_RESULT_CYCLES:
        out = out.mask(out == 0)
    return finish(out * factor, base_reasons(df, cycle, var))


def bp_columns(df, cycle):
    if "BPXOSY1" in df.columns:
        sy = [f"BPXOSY{i}" for i in range(1, 4)]
        di = [f"BPXODI{i}" for i in range(1, 4)]
        method, comp = "oscillometric", "BPXO"
    else:
        sy = [f"BPXSY{i}" for i in range(1, 5)]
        di = [f"BPXDI{i}" for i in range(1, 5)]
        method, comp = "auscultatory", "BPX"
    sbp = pd.concat([col(df, v) for v in sy], axis=1).mean(axis=1)
    dbp_raw = pd.concat([col(df, v) for v in di], axis=1)
    dbp = dbp_raw.mask(dbp_raw <= 0).mean(axis=1)
    reason = pd.Series("missing", index=df.index, dtype=object)
    reason[~df[f"_in_{comp}"].astype(bool)] = "no_record"
    min_age = target_min_age(cycle, sy[0])
    if min_age is not None:
        reason[df["RIDAGEYR"] < min_age] = "not_asked_age"
    sbp, r1 = finish(sbp, reason)
    dbp, r2 = finish(dbp, reason)
    m = pd.Series(method, index=df.index, dtype=object)
    return ({"sbp_mean": sbp, "dbp_mean": dbp, "bp_method": m},
            {"sbp_mean": r1, "dbp_mean": r2,
             "bp_method": pd.Series("observed", index=df.index, dtype=object)})


# --------------------------------------------------------------------------
# Assemble one cycle
# --------------------------------------------------------------------------

def harmonize_cycle(cycle: str):
    """Return (features, reasons) DataFrames for one cycle."""
    df = load_cycle(cycle)
    period = config.period_of(cycle)
    v, r = {}, {}

    def put(name, pair):
        v[name], r[name] = pair

    obs = pd.Series("observed", index=df.index, dtype=object)
    v["SEQN"], r["SEQN"] = df["SEQN"], obs
    v["cycle"], r["cycle"] = pd.Series(cycle, index=df.index, dtype=object), obs
    v["period"], r["period"] = pd.Series(period, index=df.index, dtype=object), obs
    v["sddsrvyr"], r["sddsrvyr"] = col(df, "SDDSRVYR"), obs
    v["strata"], r["strata"] = col(df, "SDMVSTRA"), obs
    v["psu"], r["psu"] = col(df, "SDMVPSU"), obs
    wt_var = "WTMECPRP" if "WTMECPRP" in df.columns else "WTMEC2YR"
    v["wt_mec_cycle"] = col(df, wt_var)
    v["wt_period"] = v["wt_mec_cycle"] * weights.period_factor(cycle)
    v["wt_pooled"] = v["wt_mec_cycle"] * weights.pooled_factor(cycle)
    lab_wt = col(df, "WTPH2YR") if cycle == "2021-2023" else v["wt_mec_cycle"]
    v["wt_lab_cycle"] = lab_wt
    v["wt_lab_period"] = lab_wt * weights.period_factor(cycle)
    for name in ("wt_mec_cycle", "wt_period", "wt_pooled", "wt_lab_cycle", "wt_lab_period"):
        r[name] = obs

    age = df["RIDAGEYR"].astype(float)
    v["age"], r["age"] = age, obs
    put("age_band", f_age_band(df, cycle))
    v["young_adult"] = age.between(*YOUNG_ADULT_AGES).astype(float)
    v["age_18_29"] = age.between(18, 29).astype(float)
    r["young_adult"] = r["age_18_29"] = obs
    put("sex", f_sex(df, cycle))
    put("race_eth", f_race_eth(df, cycle))
    if "RIDRETH3" in df.columns:
        put("race_eth6", f_race_eth6(df, cycle))
    else:
        v["race_eth6"] = pd.Series(np.nan, index=df.index, dtype=object)
        r["race_eth6"] = pd.Series("not_asked_cycle", index=df.index, dtype=object)
    put("pir", f_pir(df, cycle))
    put("pir_band", f_pir_band(df, cycle))
    if "DMDBORN4" in df.columns:
        put("born_us", f_born_us(df, cycle))
    else:
        v["born_us"] = pd.Series(np.nan, index=df.index)
        r["born_us"] = pd.Series("not_asked_cycle", index=df.index, dtype=object)
    put("educ", f_educ(df, cycle))
    put("marital", f_marital(df, cycle))
    put("pregnant", f_pregnant(df, cycle))

    ov, orr = outcome_columns(df, cycle)
    v.update(ov)
    r.update(orr)

    put("sleep_hours", f_sleep_hours(df, cycle))
    v["sleep_band"] = sleep_band(v["sleep_hours"])
    v["sleep_band_alt"] = sleep_band(v["sleep_hours"], round_half_up=True)
    r["sleep_band"] = r["sleep_band_alt"] = r["sleep_hours"]
    v["sleep_method"] = pd.Series(sleep_method(cycle), index=df.index, dtype=object)
    r["sleep_method"] = obs
    put("trouble_sleep_dr", f_trouble_sleep(df, cycle))

    sv, sr = smoking_columns(df, cycle)
    v.update(sv)
    r.update(sr)
    av, ar = alcohol_columns(df, cycle)
    v.update(av)
    r.update(ar)
    put("pa_ltpa_any", f_pa_ltpa_any(df, cycle))
    v["pa_instrument"] = pd.Series(pa_instrument(cycle), index=df.index, dtype=object)
    r["pa_instrument"] = obs

    put("bmi", f_bmi(df, cycle, v["pregnant"]))
    v["bmi_cat"], r["bmi_cat"] = bmi_cat(v["bmi"]), r["bmi"]

    put("diabetes", f_diabetes(df, cycle))
    put("asthma_current", f_asthma(df, cycle))
    put("hypertension_sr", yes_no(df, cycle, "BPQ020"))
    put("chronic_count_20plus", f_chronic_count(df, cycle))

    put("insured", yes_no(df, cycle, "HIQ011"))
    put("routine_care", f_routine_care(df, cycle))
    put("food_sec_adult", f_food_sec(df, cycle))
    put("food_insecure", f_food_insecure(df, cycle))

    put("srh", f_srh(df, cycle))
    v["srh_fair_poor"] = v["srh"].map({1: 0.0, 2: 0.0, 3: 0.0, 4: 1.0, 5: 1.0})
    r["srh_fair_poor"] = r["srh"]
    put("mh_prof_12m", yes_no(df, cycle, "HUQ090"))

    put("hba1c", f_lab(df, cycle, "LBXGH"))
    put("tchol", f_lab(df, cycle, "LBXTC"))
    put("hscrp_mgl", f_lab(df, cycle, "LBXHSCRP"))
    put("crp_2005_mgl", f_lab(df, cycle, "LBXCRP", factor=10.0))
    bv, br = bp_columns(df, cycle)
    v.update(bv)
    r.update(br)

    order = [f.name for f in FEATURES]
    missing = set(order) - set(v)
    extra = set(v) - set(order)
    if missing or extra:
        raise RuntimeError(f"spec and builder disagree: missing {missing}, extra {extra}")
    features = pd.DataFrame({k: v[k] for k in order})
    reasons = pd.DataFrame({k: r[k] for k in order})
    return features, reasons


def _typed(df: pd.DataFrame) -> pd.DataFrame:
    """Give each column a stable type so Parquet files are consistent."""
    out = df.copy()
    for f in FEATURES:
        if f.kind in ("categorical", "text"):
            out[f.name] = out[f.name].astype("string")
        elif f.name == "SEQN":
            out[f.name] = out[f.name].astype("int64")
        else:
            out[f.name] = pd.to_numeric(out[f.name], errors="coerce").astype("float64")
    return out


def harmonize_all():
    """Harmonize every cycle and return {period: (features, reasons)}."""
    by_period = {}
    for cycle in nhanes_io.cycle_names():
        feats, reasons = harmonize_cycle(cycle)
        period = config.period_of(cycle)
        by_period.setdefault(period, ([], []))
        by_period[period][0].append(_typed(feats))
        by_period[period][1].append(reasons.astype("string"))
    return {p: (pd.concat(f, ignore_index=True), pd.concat(r, ignore_index=True))
            for p, (f, r) in by_period.items()}


def main() -> int:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for period, (feats, reasons) in harmonize_all().items():
        path = config.PROCESSED_DIR / f"nhanes_{period}.parquet"
        rpath = config.PROCESSED_DIR / f"nhanes_{period}_missing_reasons.parquet"
        feats.to_parquet(path, index=False)
        reasons.to_parquet(rpath, index=False)
        print(f"{period}: {len(feats)} examined adults, {feats.shape[1]} columns -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
