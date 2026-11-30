"""Save and parse the CDC documentation (codebook) page of every NHANES file.

The codebook pages are the source of truth for variable wording, target ages,
value codes, skip patterns, counts and survey mode. Parsing them into tables
lets the harmonization be checked by code instead of by eye.

Two sub-commands:

``fetch``
    Save each file's documentation page (``doc_url`` in the manifest) to
    ``data/raw/nhanes/docs/<cycle>/<file>.htm``. Pages already saved are
    skipped. Checksums and dates go to ``data/nhanes_doc_manifest.csv``.

``parse``
    Parse every saved page into three committed tables in ``data/codebook/``:

    - ``variables.csv``: one row per variable, with SAS label, English text
      (the question wording), target group text and minimum and maximum
      target ages.
    - ``values.csv``: one row per code or range in each variable's value
      table, with description, count, cumulative count and "skip to" item.
    - ``sections.csv``: the narrative sections of each page (eligible sample,
      interview setting and mode, analytic notes, and so on).

Usage: ``python -m src.codebook {fetch,parse}``
"""

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from src import config, download

DOC_MANIFEST_COLUMNS = ["cycle", "file", "doc_url", "sha256", "bytes", "fetched_on"]

# Section ids used on the CDC pages (h2 id attributes).
SECTION_IDS = (
    "Component_Description",
    "Eligible_Sample",
    "Interview_Setting_and_Mode_of_Administration",
    "Description_of_Laboratory_Methodology",
    "Laboratory_Method_Files",
    "Laboratory_Quality_Assurance_and_Monitoring",
    "Protocol_and_Procedure",
    "Quality_Assurance_&_Quality_Control",
    "Data_Processing_and_Editing",
    "Analytic_Notes",
)


def _clean(text: str) -> str:
    """Collapse runs of whitespace and fix the non-breaking spaces CDC uses."""
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def doc_path(cycle: str, file: str) -> Path:
    """Return where a file's documentation page is saved."""
    return config.RAW_NHANES_DIR / "docs" / cycle / f"{file}.htm"


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

def parse_target_ages(target: str):
    """Return (min_age, max_age) found in CDC target text, or (None, None).

    Target text looks like "Both males and females 18 YEARS - 150 YEARS".
    A variable can have several target lines; the widest range is returned.
    """
    pairs = re.findall(r"(\d+)\s*YEARS?\s*-\s*(\d+)\s*YEARS?", target, flags=re.I)
    if not pairs:
        return None, None
    return min(int(a) for a, _ in pairs), max(int(b) for _, b in pairs)


def _to_int(text: str):
    text = text.replace(",", "").strip()
    return int(text) if re.fullmatch(r"\d+", text) else None


def parse_codebook(html: str, cycle: str, file: str) -> dict:
    """Parse one CDC documentation page into variable, value and section rows."""
    soup = BeautifulSoup(html, "lxml")
    variables, values, sections = [], [], []

    for sid in SECTION_IDS:
        head = soup.find("h2", id=sid)
        if head is None:
            continue
        parts = []
        for sib in head.find_next_siblings():
            if sib.name == "h2":
                break
            parts.append(sib.get_text(" ", strip=True))
        sections.append({"cycle": cycle, "file": file, "section": sid,
                         "text": _clean(" ".join(parts))})

    for block in soup.select("div.pagebreak"):
        title = block.find("h3", class_="vartitle")
        if title is None:
            continue
        fields = {}
        for dt_tag in block.find_all("dt"):
            key = _clean(dt_tag.get_text()).rstrip(":")
            dd = dt_tag.find_next_sibling("dd")
            text = _clean(dd.get_text(" ")) if dd else ""
            # A variable can have several Target lines; keep them all.
            fields[key] = f"{fields[key]} ; {text}" if key in fields else text
        name = fields.get("Variable Name") or title.get("id") or ""
        name = name.strip()
        target = fields.get("Target", "")
        min_age, max_age = parse_target_ages(target)
        variables.append({
            "cycle": cycle, "file": file, "variable": name,
            "sas_label": fields.get("SAS Label", ""),
            "english_text": fields.get("English Text", ""),
            "english_instructions": fields.get("English Instructions", ""),
            "target": target, "target_min_age": min_age, "target_max_age": max_age,
        })
        table = block.find("table", class_="values")
        if table is None:
            continue
        for order, tr in enumerate(table.select("tbody tr")):
            cells = [_clean(td.get_text(" ")) for td in tr.find_all("td")]
            if not cells:
                continue
            cells += [""] * (5 - len(cells))
            values.append({
                "cycle": cycle, "file": file, "variable": name, "order": order,
                "code": cells[0], "description": cells[1],
                "count": _to_int(cells[2]), "cumulative": _to_int(cells[3]),
                "skip_to": cells[4],
            })
    return {"variables": variables, "values": values, "sections": sections}


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def read_doc_manifest() -> pd.DataFrame:
    """Read the documentation manifest, or an empty one."""
    if config.DOC_MANIFEST_PATH.exists():
        return pd.read_csv(config.DOC_MANIFEST_PATH, dtype=str, keep_default_na=False)
    return pd.DataFrame(columns=DOC_MANIFEST_COLUMNS)


def cmd_fetch(today: str) -> int:
    """Save every documentation page not yet saved, and record checksums."""
    manifest = download.read_manifest()
    docs = read_doc_manifest().set_index(["cycle", "file"])
    session = download.make_session()
    fetched, changed = 0, []
    for _, row in manifest.iterrows():
        key = (row["cycle"], row["file"])
        path = doc_path(*key)
        if not path.exists():
            resp = session.get(row["doc_url"], timeout=120)
            resp.raise_for_status()
            if "vartitle" not in resp.text:
                print(f"ERROR: {row['doc_url']} is not a codebook page", file=sys.stderr)
                return 1
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
            fetched += 1
        sha = download.sha256_of(path)
        if key in docs.index and docs.loc[key, "sha256"] and docs.loc[key, "sha256"] != sha:
            # Documentation pages are not data, but a change should be seen.
            changed.append(f"{key[0]} {key[1]}")
        if key not in docs.index or docs.loc[key, "sha256"] != sha:
            docs.loc[key, ["doc_url", "sha256", "bytes", "fetched_on"]] = [
                row["doc_url"], sha, str(path.stat().st_size), today]
    out = docs.reset_index()[DOC_MANIFEST_COLUMNS].sort_values(["cycle", "file"])
    out.to_csv(config.DOC_MANIFEST_PATH, index=False)
    print(f"Documentation pages: {fetched} fetched, {len(out)} recorded "
          f"-> {config.DOC_MANIFEST_PATH}")
    if changed:
        print("NOTE: these documentation pages differ from the recorded checksum "
              f"(CDC may have edited them): {changed}", file=sys.stderr)
    return 0


def cmd_parse() -> int:
    """Parse every saved documentation page into the three codebook tables."""
    manifest = download.read_manifest()
    tables = {"variables": [], "values": [], "sections": []}
    missing = []
    for _, row in manifest.iterrows():
        path = doc_path(row["cycle"], row["file"])
        if not path.exists():
            missing.append(f"{row['cycle']} {row['file']}")
            continue
        parsed = parse_codebook(path.read_text(encoding="utf-8", errors="replace"),
                                row["cycle"], row["file"])
        if not parsed["variables"]:
            print(f"ERROR: no variables parsed from {path}", file=sys.stderr)
            return 1
        for name in tables:
            tables[name].extend(parsed[name])
    if missing:
        print(f"ERROR: documentation not saved (run `make codebooks`): {missing}",
              file=sys.stderr)
        return 1
    config.CODEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        df = pd.DataFrame.from_records(rows)
        for col in ("target_min_age", "target_max_age", "count", "cumulative"):
            if col in df:
                df[col] = df[col].astype("Int64")
        df.to_csv(config.CODEBOOK_DIR / f"{name}.csv", index=False)
        print(f"{name}: {len(df)} rows -> {config.CODEBOOK_DIR / f'{name}.csv'}")
    return 0


def load(name: str) -> pd.DataFrame:
    """Load one parsed codebook table ("variables", "values" or "sections")."""
    df = pd.read_csv(config.CODEBOOK_DIR / f"{name}.csv", dtype=str,
                     keep_default_na=False)
    for col in ("target_min_age", "target_max_age", "count", "cumulative", "order"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    return df


def main(argv=None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=["fetch", "parse"])
    args = parser.parse_args(argv)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    if args.command == "fetch":
        return cmd_fetch(today)
    return cmd_parse()


if __name__ == "__main__":
    sys.exit(main())


# --------------------------------------------------------------------------
# Checks against the data
# --------------------------------------------------------------------------

def _range(code: str):
    """Return (low, high) for a 'low to high' code, or None."""
    m = re.fullmatch(r"\s*(-?[\d.]+)\s+to\s+(-?[\d.]+)\s*", code)
    return (float(m.group(1)), float(m.group(2))) if m else None


def count_mismatches(values: pd.DataFrame, data: pd.Series, cycle: str, file: str,
                     variable: str) -> list:
    """Compare a raw data column with the counts printed in the CDC codebook.

    Each codebook row is a single code, a range ("1 to 11"), "." (missing)
    or "< blank >" (missing text). Single codes are counted first and ranges
    count the remaining values inside them, which is how CDC tabulates them.
    Returns a list of (code, codebook_count, data_count) that differ.
    """
    rows = values[(values["cycle"] == cycle) & (values["file"] == file)
                  & (values["variable"].str.upper() == variable.upper())]
    if rows.empty:
        return [("<no codebook rows>", None, None)]
    numeric = pd.to_numeric(data, errors="coerce")
    is_text = data.dtype == object and numeric.isna().sum() > data.isna().sum()
    singles = set()
    for code in rows["code"]:
        if _range(code) is None and code not in (".", "< blank >"):
            try:
                singles.add(float(code))
            except ValueError:
                singles.add(code)
    out = []
    for _, r in rows.iterrows():
        code, expected = r["code"], r["count"]
        if pd.isna(expected):
            continue
        rng = _range(code)
        if code in (".", "< blank >"):
            got = int(data.isna().sum()) + (int((data == "").sum()) if is_text else 0)
        elif rng is not None:
            # CDC prints range ends rounded (for example a maximum weight of
            # 158146.91752), so allow a tiny tolerance at both ends.
            tol = 1e-6 * max(1.0, abs(rng[0]), abs(rng[1]))
            inside = numeric.between(rng[0] - tol, rng[1] + tol) & ~numeric.isin(
                [s for s in singles if isinstance(s, float)])
            got = int(inside.sum())
        elif is_text:
            got = int((data == code).sum())
        else:
            got = int((numeric == float(code)).sum())
        if got != int(expected):
            out.append((code, int(expected), got))
    return out
