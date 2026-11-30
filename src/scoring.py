"""Depression screener scoring, written to be reused for other surveys (CCHS).

The PHQ-9 total is the sum of nine items, each scored 0 to 3. A total is only
computed when every item in the set has a valid answer (CLAUDE.md 5.2). Any
other value (refused, don't know, blank) makes the total missing. Item 10
(``DPQ100``, difficulty caused by the problems) is never part of any score.

Shortened scores for the sleep ablation (CLAUDE.md 7.6) use the same rule on
fewer items:

- ``PHQ7_ITEMS``: drops item 3 (sleep, ``DPQ030``) and item 4 (tiredness,
  ``DPQ040``).
- ``PHQ6_ITEMS``: also drops item 5 (appetite, ``DPQ050``), the optional
  somatic check (decision D16).

The matched cutoff for the shortened scores is set in ``docs/analysis_plan.md``
at Checkpoint 3, not here.
"""

import numpy as np
import pandas as pd

PHQ9_ITEMS = tuple(f"DPQ0{i}0" for i in range(1, 10))
PHQ_SLEEP_ITEM = "DPQ030"
PHQ_TIRED_ITEM = "DPQ040"
PHQ_APPETITE_ITEM = "DPQ050"
PHQ7_ITEMS = tuple(i for i in PHQ9_ITEMS if i not in (PHQ_SLEEP_ITEM, PHQ_TIRED_ITEM))
PHQ6_ITEMS = tuple(i for i in PHQ7_ITEMS if i != PHQ_APPETITE_ITEM)
NOT_A_SCORE_ITEM = "DPQ100"

VALID_ITEM_VALUES = (0, 1, 2, 3)
PRIMARY_CUTOFF = 10      # clinically significant depressive symptoms
SENSITIVITY_CUTOFF = 5   # sensitivity outcome (CLAUDE.md 5.2)


def clean_items(df: pd.DataFrame, items=PHQ9_ITEMS) -> pd.DataFrame:
    """Return the items with every value outside 0-3 set to missing.

    Refused (7), don't know (9) and blanks all become NaN. Values must already
    be exact integers (see ``nhanes_io.fix_sas_zeros``).
    """
    if NOT_A_SCORE_ITEM in items:
        raise ValueError(f"{NOT_A_SCORE_ITEM} is never part of a depression score")
    out = df.loc[:, list(items)].astype(float)
    return out.where(out.isin(VALID_ITEM_VALUES))


def total_score(df: pd.DataFrame, items=PHQ9_ITEMS) -> pd.Series:
    """Sum the items; NaN unless every item has a valid 0-3 answer."""
    clean = clean_items(df, items)
    total = clean.sum(axis=1, min_count=len(items))
    total[clean.isna().any(axis=1)] = np.nan
    return total


def screen_positive(total: pd.Series, cutoff: int) -> pd.Series:
    """Return 1.0 if total >= cutoff, 0.0 if below, NaN if the total is missing."""
    out = (total >= cutoff).astype(float)
    out[total.isna()] = np.nan
    return out
