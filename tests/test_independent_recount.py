"""Independent recount of the key Checkpoint 2 numbers.

This test deliberately shares no code with ``src/``: it finds files with a
glob, reads them with plain ``pandas.read_sas``, handles the SAS zero itself,
and scores the PHQ-9 with its own few lines. It must reproduce the young adult
counts in ``results/tables/participant_flow.csv``. Skipped without raw data.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "nhanes"
FLOW = ROOT / "results" / "tables" / "participant_flow.csv"
CYCLES = ["2005-2006", "2007-2008", "2009-2010", "2011-2012", "2013-2014", "2015-2016",
          "2017-2020", "2021-2023"]

pytestmark = pytest.mark.skipif(not RAW.exists(), reason="raw XPT files not downloaded")


def read(cycle, stem):
    hits = [p for p in (RAW / cycle).glob("*.xpt")
            if p.stem in (f"{stem}", f"P_{stem}") or p.stem.startswith(f"{stem}_")
            and len(p.stem) == len(stem) + 2]
    assert len(hits) == 1, (cycle, stem, hits)
    df = pd.read_sas(hits[0], format="xport")
    num = df.select_dtypes("number")
    df[num.columns] = num.where(num.abs() > 1e-70, 0.0).where(num.notna())
    return df


def recount(cycle):
    demo, dpq = read(cycle, "DEMO"), read(cycle, "DPQ")
    adults = demo[(demo["RIDSTATR"] == 2) & (demo["RIDAGEYR"] >= 18)]
    d = adults.merge(dpq, on="SEQN", how="left")
    items = d[[f"DPQ0{i}0" for i in range(1, 10)]]
    ok = items.isin([0, 1, 2, 3]).all(axis=1)
    total = items.where(ok, np.nan).sum(axis=1)
    ya = d["RIDAGEYR"].between(18, 25)
    return {"adults": len(d), "ya": int(ya.sum()), "ya_complete": int((ok & ya).sum()),
            "ya_pos10": int((ok & ya & (total >= 10)).sum()),
            "complete": int(ok.sum()), "pos10": int((ok & (total >= 10)).sum())}


def test_recount_matches_flow_table():
    flow = pd.read_csv(FLOW)
    for cycle in CYCLES:
        mine = recount(cycle)
        f = flow[flow["cycle"] == cycle].set_index("step")
        assert mine["adults"] == f.loc["3_adult", "n_all_ages_or_adults"], cycle
        assert mine["ya"] == f.loc["3_adult", "n_18_25"], cycle
        assert mine["complete"] == f.loc["5_complete", "n_all_ages_or_adults"], cycle
        assert mine["ya_complete"] == f.loc["5_complete", "n_18_25"], cycle
        assert mine["pos10"] == f.loc["5_complete", "pos10_adults"], cycle
        assert mine["ya_pos10"] == f.loc["5_complete", "pos10_18_25"], cycle
