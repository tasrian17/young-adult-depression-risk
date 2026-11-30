"""Survey weight rescaling for combined NHANES releases.

Source: NHANES Weighting tutorial, section "Constructing Weights for Combined
NHANES Survey Cycles" (https://wwwn.cdc.gov/nchs/nhanes/tutorials/weighting.aspx,
read 26 November 2026):

- "When combining two or more two-year cycles from 2001-2002 onward, new
  multi-year sample weights can be computed by simply dividing the two-year
  sample weights by the number of two-year cycles in the analysis."
- Example 5: "The 2017-March 2020 pre-pandemic files represent a 3.2-year
  period ... multiplying the 2-year weight (WTMEC2YR) for cycle 2015-2016 by
  2/5.2 ... and likewise, the 2017-March 2020 weight (WTMECPRP) by 3.2/5.2."

So each release's weight is multiplied by (years it covers) / (total years
combined). Dividing by the number of cycles is the special case where every
release covers 2 years. The tutorial also says to "exercise caution when
combining August 2021-August 2023 with earlier cycles"; the pooled weight is
only for analyses that model all three periods together (Aim 3).
"""

from src import config

# Years of data collection each release represents (NHANES weighting tutorial).
RELEASE_YEARS = {
    "2005-2006": 2.0, "2007-2008": 2.0, "2009-2010": 2.0, "2011-2012": 2.0,
    "2013-2014": 2.0, "2015-2016": 2.0, "2017-2020": 3.2, "2021-2023": 2.0,
}


def combined_factor(cycle: str, cycles) -> float:
    """Return the weight multiplier for ``cycle`` when ``cycles`` are combined."""
    cycles = list(cycles)
    if cycle not in cycles:
        raise ValueError(f"{cycle} is not among the combined cycles {cycles}")
    if len(set(cycles)) != len(cycles):
        raise ValueError("a cycle is listed twice")
    return RELEASE_YEARS[cycle] / sum(RELEASE_YEARS[c] for c in cycles)


def period_cycles(period: str) -> list:
    """Return the cycles that make up an analysis period."""
    return [c.name for c in config.CYCLES if c.period == period]


def period_factor(cycle: str) -> float:
    """Multiplier for estimates within the cycle's own period (2/12 for 2005-2016)."""
    return combined_factor(cycle, period_cycles(config.period_of(cycle)))


def pooled_factor(cycle: str) -> float:
    """Multiplier for estimates that pool all three periods (2/17.2 or 3.2/17.2)."""
    return combined_factor(cycle, [c.name for c in config.CYCLES])
