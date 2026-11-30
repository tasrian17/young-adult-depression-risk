"""Unit tests for PHQ scoring, SAS zero handling, sleep bands and weight rescaling.

No network and no downloaded data needed.
"""

import numpy as np
import pandas as pd
import pytest

from src import harmonize, nhanes_io, scoring, weights


def phq_frame(rows):
    return pd.DataFrame(rows, columns=list(scoring.PHQ9_ITEMS))


# ---------------------------------------------------------------- PHQ scoring

def test_phq9_total_requires_all_nine_items():
    df = phq_frame([[0] * 9, [3] * 9, [1] * 8 + [np.nan], [1] * 8 + [7], [1] * 8 + [9]])
    total = scoring.total_score(df)
    assert total.iloc[0] == 0 and total.iloc[1] == 27
    assert total.iloc[2:].isna().all(), "missing, refused (7) and don't know (9) give no total"


def test_zero_answers_count_as_zero_not_missing():
    df = phq_frame([[0, 0, 0, 0, 0, 0, 0, 0, 1]])
    assert scoring.total_score(df).iloc[0] == 1


def test_seven_item_score_drops_sleep_and_tiredness_only():
    assert scoring.PHQ7_ITEMS == ("DPQ010", "DPQ020", "DPQ050", "DPQ060", "DPQ070",
                                  "DPQ080", "DPQ090")
    assert scoring.PHQ6_ITEMS == ("DPQ010", "DPQ020", "DPQ060", "DPQ070", "DPQ080", "DPQ090")
    row = [1, 1, 3, 3, 1, 1, 1, 1, 1]          # sleep and tiredness = 3
    df = phq_frame([row])
    assert scoring.total_score(df).iloc[0] == 13
    assert scoring.total_score(df, scoring.PHQ7_ITEMS).iloc[0] == 7
    assert scoring.total_score(df, scoring.PHQ6_ITEMS).iloc[0] == 6


def test_seven_item_score_ignores_missing_sleep_item():
    """A refused sleep item blocks the 9-item total but not the 7-item one."""
    df = phq_frame([[1, 1, 7, 1, 1, 1, 1, 1, 1]])
    assert np.isnan(scoring.total_score(df).iloc[0])
    assert scoring.total_score(df, scoring.PHQ7_ITEMS).iloc[0] == 7


def test_dpq100_is_never_a_score_item():
    assert scoring.NOT_A_SCORE_ITEM not in scoring.PHQ9_ITEMS
    with pytest.raises(ValueError):
        scoring.clean_items(pd.DataFrame({"DPQ100": [1]}), ("DPQ100",))


def test_screen_positive_cutoffs():
    total = pd.Series([9, 10, 27, 4, 5, np.nan])
    assert scoring.screen_positive(total, 10).tolist()[:5] == [0, 1, 1, 0, 0]
    assert scoring.screen_positive(total, 5).tolist()[:5] == [1, 1, 1, 0, 1]
    assert np.isnan(scoring.screen_positive(total, 10).iloc[5])


# ---------------------------------------------------------------- SAS zeros

def test_sas_transport_zero_is_fixed():
    """pandas.read_sas returns 0 as about 5.4e-79; it must become exactly 0."""
    df = pd.DataFrame({"x": [5.397605346934028e-79, 1.0, np.nan, 2.5], "s": list("abcd")})
    out = nhanes_io.fix_sas_zeros(df)
    assert out["x"].iloc[0] == 0.0
    assert out["x"].iloc[1] == 1.0 and np.isnan(out["x"].iloc[2]) and out["x"].iloc[3] == 2.5
    assert (out["s"] == df["s"]).all()


# ---------------------------------------------------------------- sleep bands

def test_sleep_band_rounding_rule_primary():
    """Bands use the reported value, so half hours fall to the lower band."""
    hours = pd.Series([3.0, 5.5, 6.0, 6.5, 7.0, 8.5, 9.0, 12.0, np.nan])
    got = harmonize.sleep_band(hours).tolist()
    assert got[:8] == ["<6", "<6", "6-<7", "6-<7", "7-<9", "7-<9", ">=9", ">=9"]
    assert pd.isna(got[8])


def test_sleep_band_whole_hours_match_half_hours_rounded_down():
    """A whole-hour answer and a half-hour value just above it share a band."""
    whole = harmonize.sleep_band(pd.Series([5.0, 6.0, 7.0, 8.0, 9.0]))
    half = harmonize.sleep_band(pd.Series([5.5, 6.5, 7.5, 8.5, 9.5]))
    assert whole.tolist() == half.tolist()


def test_sleep_band_alternative_rounds_half_up():
    hours = pd.Series([5.5, 6.5, 8.5, 6.0])
    got = harmonize.sleep_band(hours, round_half_up=True).tolist()
    assert got == ["6-<7", "7-<9", ">=9", "6-<7"]


def test_sleep_method_by_cycle():
    assert harmonize.sleep_method("2013-2014") == "asked_whole_hours"
    assert harmonize.sleep_method("2015-2016") == "derived_times_v2015"
    assert harmonize.sleep_method("2017-2020") == "derived_times_v2017"
    assert harmonize.sleep_method("2021-2023") == "derived_times_v2017"


# ---------------------------------------------------------------- other recodes

def test_alcohol_frequency_bins():
    days = pd.Series([0, 1, 11, 12, 51, 52, 365, np.nan])
    assert harmonize.alc_freq_bins(days).tolist()[:7] == [
        "none", "lt_monthly", "lt_monthly", "monthly", "monthly", "weekly_plus", "weekly_plus"]


def test_alq121_categories_land_in_the_right_bin():
    """2017-2023 categories must map to the same bins as days per year."""
    expect = {0: "none", 1: "weekly_plus", 2: "weekly_plus", 3: "weekly_plus",
              4: "weekly_plus", 5: "weekly_plus", 6: "monthly", 7: "monthly",
              8: "lt_monthly", 9: "lt_monthly", 10: "lt_monthly"}
    days = pd.Series(list(harmonize.ALQ121_DAYS.values()), index=harmonize.ALQ121_DAYS)
    assert harmonize.alc_freq_bins(days).to_dict() == expect


def test_pir_bands_follow_data_brief_527():
    pir = pd.Series([0.0, 0.99, 1.0, 1.99, 2.0, 3.99, 4.0, 5.0, np.nan])
    assert harmonize.pir_band(pir).tolist()[:8] == [
        "<1", "<1", "1-<2", "1-<2", "2-<4", "2-<4", ">=4", ">=4"]


def test_bmi_categories():
    bmi = pd.Series([18.4, 18.5, 24.9, 25.0, 29.9, 30.0])
    assert harmonize.bmi_cat(bmi).tolist() == [
        "under", "healthy", "healthy", "over", "over", "obese"]


# ---------------------------------------------------------------- weights

def test_within_period_factors():
    assert weights.period_factor("2005-2006") == pytest.approx(2 / 12)
    assert weights.period_factor("2015-2016") == pytest.approx(1 / 6)
    assert weights.period_factor("2017-2020") == pytest.approx(1.0)
    assert weights.period_factor("2021-2023") == pytest.approx(1.0)


def test_pooled_factors_follow_nchs_example_5():
    assert weights.pooled_factor("2009-2010") == pytest.approx(2 / 17.2)
    assert weights.pooled_factor("2017-2020") == pytest.approx(3.2 / 17.2)
    assert weights.pooled_factor("2021-2023") == pytest.approx(2 / 17.2)
    total = sum(weights.pooled_factor(c) for c in weights.RELEASE_YEARS)
    assert total == pytest.approx(1.0)


def test_nchs_tutorial_example_reproduced():
    """2015-2016 + 2017-March 2020: 2/5.2 and 3.2/5.2 (NCHS tutorial, example 5)."""
    cyc = ["2015-2016", "2017-2020"]
    assert weights.combined_factor("2015-2016", cyc) == pytest.approx(2 / 5.2)
    assert weights.combined_factor("2017-2020", cyc) == pytest.approx(3.2 / 5.2)


def test_combined_factor_rejects_bad_input():
    with pytest.raises(ValueError):
        weights.combined_factor("2005-2006", ["2007-2008"])
    with pytest.raises(ValueError):
        weights.combined_factor("2005-2006", ["2005-2006", "2005-2006"])
