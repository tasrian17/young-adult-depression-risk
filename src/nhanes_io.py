"""Read downloaded NHANES XPT files into pandas.

``pandas.read_sas`` returns the value 0 stored in a SAS transport file as a
tiny number (about 5.4e-79), not as 0. Left alone, every test such as
``x == 0`` fails silently (for example, every PHQ-9 answer "not at all").
``read_xpt`` replaces these values with exact zeros.
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from src import config, download

# Largest absolute value treated as a SAS transport zero. Real NHANES values
# are never this small; the artefact is about 5.4e-79.
SAS_ZERO_TOLERANCE = 1e-70


def fix_sas_zeros(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with SAS transport near-zero floats set to exactly 0."""
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_float_dtype(out[col]):
            vals = out[col].to_numpy()
            tiny = np.isfinite(vals) & (np.abs(vals) < SAS_ZERO_TOLERANCE) & (vals != 0)
            if tiny.any():
                vals = vals.copy()
                vals[tiny] = 0.0
                out[col] = vals
    return out


def read_xpt(path) -> pd.DataFrame:
    """Read one XPT file, fix SAS zeros, decode text and make SEQN an integer."""
    df = pd.read_sas(path, format="xport", encoding="latin-1")
    df = fix_sas_zeros(df)
    if "SEQN" in df.columns:
        df["SEQN"] = df["SEQN"].astype("int64")
    return df


@lru_cache(maxsize=None)
def _manifest_index() -> dict:
    manifest = download.read_manifest()
    return {(r["cycle"], r["component"]): r for _, r in manifest.iterrows()}


def file_name(cycle: str, component: str):
    """Return the CDC file name for a component in a cycle, or None if not listed."""
    row = _manifest_index().get((cycle, component))
    return None if row is None else row["file"]


@lru_cache(maxsize=None)
def _load_cached(cycle: str, component: str) -> pd.DataFrame:
    row = _manifest_index()[(cycle, component)]
    return read_xpt(download.local_path(row))


def load(cycle: str, component: str):
    """Return a component's data for a cycle (a copy), or None if CDC lists no file."""
    if (cycle, component) not in _manifest_index():
        return None
    return _load_cached(cycle, component).copy()


def cycle_names() -> list:
    """Return the cycle names in order."""
    return [c.name for c in config.CYCLES]
