"""Tests that check the harmonization against the CDC codebooks and the data.

- Spec against codebook: uses the committed tables in ``data/codebook/``.
- Data against codebook counts: needs the raw XPT files (``make data``);
  skipped if they are not present.
- Processed data: uses the committed Parquet files in ``data/processed/``.
"""

from pathlib import Path

import pandas as pd
import pytest

from src import codebook, config, download
from src.harmonize_spec import (FEATURES, FEATURES_BY_NAME, MAIN_PREDICTORS, NEVER_FEATURES,
                                SOURCE_VARS)

FIXTURES = Path(__file__).parent / "fixtures"
PERIODS = ("earlier", "pre_pandemic", "recent")

# The CDC page for BMX_G (2011-2012) prints no value table for BMXBMI.
NO_VALUE_TABLE = {("2011-2012", "BMXBMI")}


@pytest.fixture(scope="module")
def cb_vars():
    return codebook.load("variables")


@pytest.fixture(scope="module")
def cb_values():
    return codebook.load("values")


def file_of(cycle, component):
    m = download.read_manifest()
    row = m[(m["cycle"] == cycle) & (m["component"] == component)]
    return None if row.empty else row["file"].iloc[0]


def raw_data_present() -> bool:
    m = download.read_manifest()
    return all(download.local_path(r).exists() for _, r in m.iterrows())


needs_raw = pytest.mark.skipif(not raw_data_present(), reason="raw XPT files not downloaded")


# ---------------------------------------------------------------- codebook parser

def test_codebook_parser_on_saved_page():
    html = (FIXTURES / "codebook_DPQ_L_trimmed.htm").read_text()
    parsed = codebook.parse_codebook(html, "2021-2023", "DPQ_L")
    names = [v["variable"] for v in parsed["variables"]]
    assert names == ["DPQ010", "DPQ020", "DPQ100"]
    dpq010 = parsed["variables"][0]
    assert dpq010["target_min_age"] == 18 and dpq010["target_max_age"] == 150
    assert "little interest or pleasure" in dpq010["english_text"].lower()
    codes = [v["code"] for v in parsed["values"] if v["variable"] == "DPQ010"]
    assert codes[:4] == ["0", "1", "2", "3"] and "7" in codes and "9" in codes
    sections = {s["section"]: s["text"] for s in parsed["sections"]}
    assert "ACASI" in sections["Interview_Setting_and_Mode_of_Administration"]
    assert "read English or Spanish" in sections["Eligible_Sample"]


def test_target_age_parsing():
    assert codebook.parse_target_ages("Both males and females 20 YEARS - 150 YEARS") == (20, 150)
    assert codebook.parse_target_ages(
        "Females only 20 YEARS - 44 YEARS ; Both 8 YEARS - 59 YEARS") == (8, 59)
    assert codebook.parse_target_ages("") == (None, None)


# ---------------------------------------------------------------- spec against codebook

def test_every_source_variable_is_documented(cb_vars):
    documented = set(zip(cb_vars["cycle"], cb_vars["file"], cb_vars["variable"].str.upper()))
    missing = []
    for var, src in SOURCE_VARS.items():
        for cycle in src.cycles:
            f = file_of(cycle, src.component)
            if f is None or (cycle, f, var) not in documented:
                missing.append((cycle, src.component, var))
    assert not missing, f"not in the CDC codebook: {missing}"


def test_missing_codes_match_codebook_labels(cb_values):
    """Codes treated as refused/don't know are exactly those CDC labels so."""
    problems = []
    for var, src in SOURCE_VARS.items():
        for cycle in src.cycles:
            f = file_of(cycle, src.component)
            rows = cb_values[(cb_values["cycle"] == cycle) & (cb_values["file"] == f)
                             & (cb_values["variable"].str.upper() == var)]
            labelled = set()
            for _, r in rows.iterrows():
                d = r["description"].strip().lower().replace("’", "'")
                if d.startswith("refused") or d.startswith("don't know"):
                    labelled.add(float(r["code"]))
            if labelled != {float(c) for c in src.missing_in(cycle)}:
                problems.append((cycle, f, var, sorted(labelled), src.missing_in(cycle)))
    assert not problems, problems


def test_other_missing_codes_are_documented(cb_values):
    """LBXGH 0 means 'No Lab Result' in 2021-2023."""
    rows = cb_values[(cb_values["file"] == "GHB_L") & (cb_values["variable"] == "LBXGH")]
    assert "No Lab Result" in rows.set_index("code").loc["0", "description"]


def test_stratum_ranges_do_not_overlap(cb_values):
    rows = cb_values[(cb_values["variable"] == "SDMVSTRA") & cb_values["code"].str.contains(" to ")]
    ranges = sorted(tuple(map(int, c.split(" to "))) for c in rows["code"])
    for (lo1, hi1), (lo2, hi2) in zip(ranges, ranges[1:]):
        assert hi1 < lo2, f"strata overlap: {lo1}-{hi1} and {lo2}-{hi2}"


def test_trouble_sleeping_absent_in_2021_2023(cb_vars):
    """SLQ050 exists through 2017-March 2020 and not in SLQ_L."""
    slq050 = cb_vars[cb_vars["variable"] == "SLQ050"]
    assert "2021-2023" not in set(slq050["cycle"])
    assert set(slq050["cycle"]) == set(config.CYCLES_BY_NAME) - {"2021-2023"}


def test_dpq_mode_change_documented():
    s = codebook.load("sections")
    mode = s[s["section"] == "Interview_Setting_and_Mode_of_Administration"].set_index("file")
    assert "ACASI" in mode.loc["DPQ_L", "text"]
    assert "CAPI" in mode.loc["P_DPQ", "text"]
    assert "ACASI" in mode.loc["ALQ_L", "text"]


# ---------------------------------------------------------------- feature rules

def test_never_features_are_not_main():
    for name in NEVER_FEATURES:
        if name in FEATURES_BY_NAME:
            assert FEATURES_BY_NAME[name].status != "main", name
    assert not set(NEVER_FEATURES) & set(MAIN_PREDICTORS)
    assert "srh" not in MAIN_PREDICTORS and "trouble_sleep_dr" not in MAIN_PREDICTORS


def test_main_predictors_are_main_features():
    for name in MAIN_PREDICTORS:
        assert FEATURES_BY_NAME[name].status == "main", name
        assert FEATURES_BY_NAME[name].available == tuple(config.CYCLES_BY_NAME), name


def test_feature_names_unique():
    names = [f.name for f in FEATURES]
    assert len(names) == len(set(names))


# ---------------------------------------------------------------- data against codebook

@needs_raw
def test_raw_counts_match_codebook(cb_values):
    from src import nhanes_io
    problems = []
    for var, src in SOURCE_VARS.items():
        for cycle in src.cycles:
            if (cycle, var) in NO_VALUE_TABLE:
                continue
            data = nhanes_io.load(cycle, src.component)
            f = nhanes_io.file_name(cycle, src.component)
            mm = codebook.count_mismatches(cb_values, data[var], cycle, f, var)
            if mm:
                problems.append((cycle, f, var, mm[:3]))
    assert not problems, problems


# ---------------------------------------------------------------- processed data

@pytest.fixture(scope="module")
def processed():
    return {p: pd.read_parquet(config.PROCESSED_DIR / f"nhanes_{p}.parquet") for p in PERIODS}


def test_processed_columns_match_spec(processed):
    for p, df in processed.items():
        assert list(df.columns) == [f.name for f in FEATURES], p


def test_period_split_in_processed_data(processed):
    for p, df in processed.items():
        assert set(df["period"]) == {p}
        assert set(df["cycle"]) == {c.name for c in config.CYCLES if c.period == p}
    assert not any("2017-2018" in set(df["cycle"]) for df in processed.values())


def test_one_row_per_participant_and_adults_only(processed):
    allrows = pd.concat(processed.values())
    assert allrows["SEQN"].is_unique
    assert allrows["age"].min() >= 18


def test_strata_unique_to_cycle(processed):
    allrows = pd.concat(processed.values())
    per_stratum = allrows.groupby("strata")["cycle"].nunique()
    assert (per_stratum == 1).all()


def test_phq9_consistent_with_items(processed):
    for df in processed.values():
        items = df[[f"dpq0{i}0" for i in range(1, 10)]]
        complete = items.notna().all(axis=1)
        assert (df["phq9"].notna() == complete).all()
        assert (df.loc[complete, "phq9"] == items[complete].sum(axis=1)).all()
        assert df["phq9"].dropna().between(0, 27).all()
        pos = df["phq9_ge10"].dropna()
        assert (pos == (df.loc[pos.index, "phq9"] >= 10)).all()


def test_period_weights_sum_to_cycle_weights(processed):
    """Within-period weights sum to the average population of the period's cycles."""
    early = processed["earlier"]
    by_cycle = early.groupby("cycle")["wt_mec_cycle"].sum()
    assert early["wt_period"].sum() == pytest.approx(by_cycle.mean(), rel=1e-9)
    for p in ("pre_pandemic", "recent"):
        df = processed[p]
        assert (df["wt_period"] == df["wt_mec_cycle"]).all()


def test_values_in_declared_levels(processed):
    for f in FEATURES:
        if not f.levels:
            continue
        for df in processed.values():
            got = set(df[f.name].dropna().unique())
            assert got <= set(f.levels), (f.name, got - set(f.levels))


def test_by_design_gaps_are_coded(processed):
    """18-19 year olds in 2005-2010 have no adult alcohol data, coded as such."""
    reasons = pd.read_parquet(config.PROCESSED_DIR / "nhanes_earlier_missing_reasons.parquet")
    df = processed["earlier"]
    mask = df["cycle"].isin(["2005-2006", "2007-2008", "2009-2010"]) & df["age"].between(18, 19)
    assert (reasons.loc[mask, "alc_freq"] == "not_asked_age").all()
    assert df.loc[mask, "alc_freq"].isna().all()
    recent_r = pd.read_parquet(config.PROCESSED_DIR / "nhanes_recent_missing_reasons.parquet")
    assert (recent_r["trouble_sleep_dr"] == "not_asked_cycle").all()


def test_sleep_hours_limited_to_common_range(processed):
    for df in processed.values():
        assert df["sleep_hours"].dropna().between(3, 12).all()


def test_processed_size_under_limit():
    total = sum(p.stat().st_size for p in config.PROCESSED_DIR.glob("*.parquet"))
    assert total < 50 * 1024 * 1024


# ---------------------------------------------------------------- generated docs

def test_generated_docs_are_up_to_date():
    """Rerun `python -m src.report_harmonization` if this fails."""
    from src import report_harmonization as rh
    assert rh.TABLE_PATH.read_text() == rh.build_table()
    assert rh.DICT_PATH.read_text() == rh.build_dictionary()


def test_data_brief_527_check_matches():
    """Our 2021-2023 counts and weighted prevalence equal the published table."""
    t = pd.read_csv(config.TABLES_DIR / "check_data_brief_527.csv")
    assert t["n_match"].all() and t["within_0_05_points"].all()
