"""Participant flow, sample sizes, missingness and pipeline checks (Checkpoint 2).

Nothing here models or relates features to the outcome. The only use of the
outcome is to count positive screens and, for one pipeline check, a weighted
prevalence compared with NCHS Data Brief 527.

Outputs in ``results/tables/``:

- ``participant_flow.csv``: steps from interviewed to analysable, per cycle and
  period, for all adults and for ages 18 to 25, with positive screens.
- ``sample_sizes.csv``: complete PHQ-9 n and n positive by period, age band and
  subgroup (sex, race and Hispanic origin, income band).
- ``complete_case.csv``: n with complete PHQ-9 and each main predictor, and with
  all main predictors together.
- ``missingness.csv``: missing values of each feature by period, age group and
  reason, among participants with a complete PHQ-9.
- ``no_phq_answers.csv``: who has a screener record but no answers, by cycle,
  with interpreter, proxy and birthplace breakdowns (the 2021-2023 language rule).
- ``sleep_band_rules.csv``: sleep band shares in 2013-2014 (whole hours) and
  2015-2016 (half hours) under the primary and alternative rounding rules.
- ``check_data_brief_527.csv``: our 2021-2023 counts and weighted prevalence
  against the published table.

Figure: ``results/figures/participant_flow.png`` (300 dpi).
"""

import sys

import numpy as np
import pandas as pd

from src import config, nhanes_io
from src.harmonize_spec import MAIN_PREDICTORS

PERIODS = ("earlier", "pre_pandemic", "recent")
AGE_GROUPS = ("18-19", "20-25", "26+")

# NCHS Data Brief 527 (Brody and Hughes, April 2025), data table for Figure 1:
# August 2021-August 2023, PHQ-9 >= 10. (sex, age group): (n, percent, SE).
DATA_BRIEF_527 = {
    ("all", "20-39"): (1338, 16.6, 1.8), ("all", "40-59"): (1478, 10.8, 0.8),
    ("all", "60+"): (2394, 8.7, 0.8),
    ("female", "20-39"): (732, 19.0, 2.1), ("female", "40-59"): (810, 13.8, 1.3),
    ("female", "60+"): (1304, 10.6, 1.1),
    ("male", "20-39"): (606, 14.3, 2.3), ("male", "40-59"): (668, 7.9, 1.2),
    ("male", "60+"): (1090, 6.5, 1.3),
}


def load_processed():
    """Return all three periods' features and reasons, stacked."""
    feats = [pd.read_parquet(config.PROCESSED_DIR / f"nhanes_{p}.parquet") for p in PERIODS]
    reasons = [pd.read_parquet(config.PROCESSED_DIR / f"nhanes_{p}_missing_reasons.parquet")
               for p in PERIODS]
    return pd.concat(feats, ignore_index=True), pd.concat(reasons, ignore_index=True)


def age_group(age: pd.Series) -> pd.Series:
    return pd.cut(age, [17, 19, 25, 200], labels=list(AGE_GROUPS)).astype(str)


# --------------------------------------------------------------------------
# Participant flow
# --------------------------------------------------------------------------

def flow_table(feats: pd.DataFrame) -> pd.DataFrame:
    """Return the flow counts per cycle, plus period totals."""
    records = []
    complete_main = feats[list(MAIN_PREDICTORS)].notna().all(axis=1)
    for cycle in nhanes_io.cycle_names():
        demo = nhanes_io.load(cycle, "DEMO")
        f = feats[feats["cycle"] == cycle]
        cm = complete_main[f.index]
        ya = f["young_adult"] == 1
        answered = f["phq9_n_valid"] > 0
        complete = f["phq9"].notna()
        steps = [
            ("1_interviewed", "Interviewed (all ages)", len(demo), None, None),
            ("2_examined", "Examined in the MEC (all ages)", int((demo["RIDSTATR"] == 2).sum()),
             None, None),
            ("3_adult", "Examined, aged 18+ (all have a DPQ record)", len(f), int(ya.sum()), None),
            ("4_answered", "Answered at least one PHQ-9 item", int(answered.sum()),
             int((answered & ya).sum()), None),
            ("5_complete", "All nine PHQ-9 items valid", int(complete.sum()),
             int((complete & ya).sum()), None),
            ("6_complete_main", "Also complete on all main predictors",
             int((complete & cm).sum()), int((complete & cm & ya).sum()), None),
        ]
        pos = f["phq9_ge10"] == 1
        for key, label, n_all, n_ya, _ in steps:
            row = {"cycle": cycle, "period": config.period_of(cycle), "step": key,
                   "label": label, "n_all_ages_or_adults": n_all, "n_18_25": n_ya}
            if key == "5_complete":
                row["pos10_adults"] = int(pos.sum())
                row["pos10_18_25"] = int((pos & ya).sum())
            if key == "6_complete_main":
                row["pos10_adults"] = int((pos & cm).sum())
                row["pos10_18_25"] = int((pos & cm & ya).sum())
            records.append(row)
    out = pd.DataFrame.from_records(records)
    totals = (out.groupby(["period", "step", "label"], sort=False)
              [["n_all_ages_or_adults", "n_18_25", "pos10_adults", "pos10_18_25"]]
              .sum(min_count=1).reset_index())
    totals.insert(0, "cycle", "period total")
    return pd.concat([out, totals], ignore_index=True)


# --------------------------------------------------------------------------
# Sample sizes, complete cases, missingness
# --------------------------------------------------------------------------

def sample_sizes(feats: pd.DataFrame) -> pd.DataFrame:
    """Complete PHQ-9 n and positives by period x age band x subgroup."""
    d = feats[feats["phq9"].notna()].copy()
    d["all"] = "all"
    records = []
    for by in ("all", "sex", "race_eth", "pir_band"):
        for (period, band, level), g in d.groupby(["period", "age_band", by], dropna=False):
            n, pos = len(g), int((g["phq9_ge10"] == 1).sum())
            records.append({"period": period, "age_band": band, "subgroup": by,
                            "level": "missing" if pd.isna(level) else level,
                            "n_complete_phq9": n, "n_phq9_ge10": pos,
                            "n_phq9_ge5": int((g["phq9_ge5"] == 1).sum()),
                            "flag_n_lt_30": n < 30, "flag_events_lt_10": pos < 10})
    return pd.DataFrame.from_records(records)


def complete_case(feats: pd.DataFrame) -> pd.DataFrame:
    d = feats[feats["phq9"].notna()]
    records = []
    for (period, ya), g in d.groupby(["period", d["young_adult"] == 1]):
        row = {"period": period, "group": "18-25" if ya else "26+", "n_complete_phq9": len(g)}
        for p in MAIN_PREDICTORS:
            row[f"n_with_{p}"] = int(g[p].notna().sum())
        cm = g[list(MAIN_PREDICTORS)].notna().all(axis=1)
        row["n_complete_all_main"] = int(cm.sum())
        row["n_pos10_complete_all_main"] = int((cm & (g["phq9_ge10"] == 1)).sum())
        records.append(row)
    return pd.DataFrame.from_records(records)


def missingness(feats: pd.DataFrame, reasons: pd.DataFrame) -> pd.DataFrame:
    keep = feats["phq9"].notna()
    f, r = feats[keep], reasons[keep]
    groups = age_group(f["age"])
    skip = {"SEQN", "cycle", "period", "sddsrvyr", "strata", "psu"}
    records = []
    for col in [c for c in r.columns if c not in skip]:
        tab = pd.crosstab([f["period"], f["cycle"], groups], r[col])
        for (period, cycle, grp), row in tab.iterrows():
            n = int(row.sum())
            for reason, count in row.items():
                if reason != "observed" and count:
                    records.append({"feature": col, "period": period, "cycle": cycle,
                                    "age_group": grp, "reason": reason, "n_missing": int(count),
                                    "n_group": n, "pct_missing": round(100 * count / n, 1)})
    return pd.DataFrame.from_records(records)


# --------------------------------------------------------------------------
# Who has no PHQ-9 answers (the 2021-2023 language rule)
# --------------------------------------------------------------------------

def no_answers(feats: pd.DataFrame) -> pd.DataFrame:
    """Share of examined adults with a DPQ record but no answers, with breakdowns.

    2021-2023 releases no interpreter, proxy or language variables, so the
    language and reading rule cannot be isolated. For earlier cycles the MEC
    interview interpreter and proxy flags show how much of the gap they explain.
    Birthplace (2011 on) and Hispanic origin are shown for every cycle.
    """
    records = []
    for cycle in nhanes_io.cycle_names():
        demo = nhanes_io.load(cycle, "DEMO").set_index("SEQN")
        f = feats[feats["cycle"] == cycle].set_index("SEQN")
        none = f["phq9_n_valid"] == 0
        base = {"cycle": cycle, "period": config.period_of(cycle)}

        def add(group, level, mask):
            n = int(mask.sum())
            k = int((none & mask).sum())
            records.append({**base, "group": group, "level": level, "n_adults": n,
                            "n_no_answers": k,
                            "pct_no_answers": round(100 * k / n, 1) if n else np.nan})

        add("all", "all adults 18+", pd.Series(True, index=f.index))
        add("age", "18-25", f["young_adult"] == 1)
        for var, label in (("MIAINTRP", "interpreter used in MEC interview"),
                           ("MIAPROXY", "proxy used in MEC interview")):
            if var in demo.columns:
                v = demo.loc[f.index, var]
                add(label, "yes", v == 1)
                add(label, "no", v == 2)
                add(label, "not recorded", v.isna())
        hisp = f["race_eth"].isin(["mexican_american", "other_hispanic"])
        add("Hispanic origin", "Hispanic", hisp)
        add("Hispanic origin", "not Hispanic", ~hisp)
        if f["born_us"].notna().any():
            add("birthplace", "born in US", f["born_us"] == 1)
            add("birthplace", "born elsewhere", f["born_us"] == 0)
    return pd.DataFrame.from_records(records)


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def sleep_band_rules(feats: pd.DataFrame) -> pd.DataFrame:
    """Band shares around the 2015 method change, under both rounding rules."""
    records = []
    for cycle in ("2013-2014", "2015-2016", "2017-2020"):
        f = feats[(feats["cycle"] == cycle) & feats["sleep_hours"].notna()]
        for rule, colname in (("primary (value as reported)", "sleep_band"),
                              ("alternative (half hours up)", "sleep_band_alt")):
            for band in ("<6", "6-<7", "7-<9", ">=9"):
                m = f[colname] == band
                records.append({"cycle": cycle, "rule": rule, "band": band,
                                "n": int(m.sum()),
                                "pct_unweighted": round(100 * m.mean(), 1),
                                "pct_weighted": round(100 * np.average(m, weights=f["wt_period"]),
                                                      1)})
        records.append({"cycle": cycle, "rule": "share of half-hour values", "band": "x.5",
                        "n": int((f["sleep_hours"] % 1 != 0).sum()),
                        "pct_unweighted": round(100 * (f["sleep_hours"] % 1 != 0).mean(), 1),
                        "pct_weighted": np.nan})
    return pd.DataFrame.from_records(records)


def check_data_brief_527(feats: pd.DataFrame) -> pd.DataFrame:
    """Weighted PHQ-9 >= 10 prevalence for 2021-2023 against Data Brief 527.

    Point estimates only, with the published standard error for scale.
    Design-based standard errors are computed at Checkpoint 5.
    """
    d = feats[(feats["cycle"] == "2021-2023") & feats["phq9"].notna()]
    grp = pd.cut(d["age"], [19, 39, 59, 200], labels=["20-39", "40-59", "60+"]).astype(str)
    records = []
    for (sex, age), (n_pub, pct_pub, se_pub) in DATA_BRIEF_527.items():
        m = (grp == age) & ((d["sex"] == sex) if sex != "all" else True)
        g = d[m]
        pct = 100 * np.average(g["phq9_ge10"], weights=g["wt_period"])
        records.append({"sex": sex, "age_group": age, "n_ours": len(g), "n_published": n_pub,
                        "pct_ours": round(pct, 1), "pct_published": pct_pub,
                        "se_published": se_pub, "diff_pct_points": round(pct - pct_pub, 2),
                        "n_match": len(g) == n_pub,
                        "within_0_05_points": abs(pct - pct_pub) <= 0.05})
    return pd.DataFrame.from_records(records)


# --------------------------------------------------------------------------
# Figure
# --------------------------------------------------------------------------

INK, MUTED, EDGE, FILL, SIDE = "#1f2328", "#57606a", "#8c959f", "#f6f8fa", "#ffffff"


def flow_figure(flow: pd.DataFrame, path):
    """Draw a box-and-arrow flow diagram, one column per period."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch

    t = flow[flow["cycle"] == "period total"].set_index(["period", "step"])
    titles = {"earlier": "2005-2016 (6 cycles)", "pre_pandemic": "2017-March 2020",
              "recent": "Aug 2021-Aug 2023"}
    steps = ["1_interviewed", "2_examined", "3_adult", "4_answered", "5_complete",
             "6_complete_main"]
    short = {"1_interviewed": "Interviewed\n(all ages)",
             "2_examined": "Examined in MEC\n(all ages)",
             "3_adult": "Examined, 18+",
             "4_answered": "Answered at least\none PHQ-9 item",
             "5_complete": "Complete PHQ-9",
             "6_complete_main": "Also complete on\nmain predictors"}
    exclusion = {"2_examined": "not examined", "3_adult": "under 18",
                 "4_answered": "no PHQ-9 answers", "5_complete": "only 1-8 valid items",
                 "6_complete_main": "a main predictor missing"}

    fig, axes = plt.subplots(1, 3, figsize=(13, 8.2), dpi=300)
    for ax, period in zip(axes, PERIODS):
        ax.set_xlim(0, 10)
        ax.set_ylim(0, len(steps) * 1.45 + 0.6)
        ax.axis("off")
        ax.set_title(titles[period], fontsize=12, color=INK, fontweight="bold", loc="left")
        prev = None
        for i, step in enumerate(steps):
            y = (len(steps) - 1 - i) * 1.45 + 0.4
            row = t.loc[(period, step)]
            n = int(row["n_all_ages_or_adults"])
            text = f"{short[step]}\nn = {n:,}"
            if not pd.isna(row["n_18_25"]):
                text += f"\n18-25: {int(row['n_18_25']):,}"
            if step in ("5_complete", "6_complete_main"):
                text += f"  (PHQ-9 ≥ 10: {int(row['pos10_18_25'])})"
            box = FancyBboxPatch((0.2, y), 5.6, 1.05, boxstyle="round,pad=0.02,rounding_size=0.08",
                                 linewidth=1.0, edgecolor=EDGE, facecolor=FILL)
            ax.add_patch(box)
            ax.text(0.45, y + 0.52, text, va="center", ha="left", fontsize=7.6, color=INK)
            if prev is not None:
                ax.annotate("", xy=(3.0, y + 1.05), xytext=(3.0, y + 1.45),
                            arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.0))
                dropped = prev - n
                ax.text(6.1, y + 1.25, f"− {dropped:,} {exclusion[step]}", va="center",
                        ha="left", fontsize=7.0, color=MUTED)
            prev = n
    fig.suptitle("NHANES participant flow by analysis period", x=0.02, ha="left",
                 fontsize=13, color=INK)
    fig.text(0.02, 0.015,
             "18-25 counts start at the 18+ step. 'Main predictors' are listed in "
             "src/harmonize_spec.py (MAIN_PREDICTORS). 2021-2023 PHQ-9 eligibility "
             "also required reading English or Spanish (DPQ_L codebook).",
             fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    fig.savefig(path, dpi=300)
    plt.close(fig)


def main() -> int:
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    feats, reasons = load_processed()
    flow = flow_table(feats)
    outputs = {
        "participant_flow.csv": flow,
        "sample_sizes.csv": sample_sizes(feats),
        "complete_case.csv": complete_case(feats),
        "missingness.csv": missingness(feats, reasons),
        "no_phq_answers.csv": no_answers(feats),
        "sleep_band_rules.csv": sleep_band_rules(feats),
        "check_data_brief_527.csv": check_data_brief_527(feats),
    }
    for name, df in outputs.items():
        df.to_csv(config.TABLES_DIR / name, index=False)
        print(f"{name}: {len(df)} rows")
    flow_figure(flow, config.FIGURES_DIR / "participant_flow.png")
    print(f"figure -> {config.FIGURES_DIR / 'participant_flow.png'}")
    db = outputs["check_data_brief_527.csv"]
    if not (db["n_match"] & db["within_0_05_points"]).all():
        print("WARNING: Data Brief 527 check does not match; see the table.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
