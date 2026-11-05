"""Compare two pinned historical constituent sources; not a PIT validation.

The lawcal source represents Wikipedia revisions and an issuer CIK, not a
permanent security identifier. Johnbrick uses source-specific ticker labels.
Exact and dot/dash-normalized set differences are diagnostics for follow-up;
no automatic relabelling, membership repair or factor results are generated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
LAWCAL = BASE / "data/lawcal_sp500_bb43682b/components_history.csv"
JOHN = BASE / "data/sp500_20261031/membership_intervals.parquet"
LAWCAL_SHA256 = "d85a60de644fa6e0a8bb53cf6fd98c65a6928c13d34d3b4e207f818baed74855"
JOHN_SHA256 = "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0"
DATES = ("2010-12-31", "2015-12-31", "2020-12-31", "2022-12-30", "2025-12-31")


def _hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _date_series(values: pd.Series, *, allow_blank: bool) -> tuple[pd.Series, pd.Series]:
    clean = values.astype("string").fillna("").str.strip()
    valid = clean.str.fullmatch(r"\d{4}-\d{2}-\d{2}\*?")
    if not (valid | (allow_blank & clean.eq(""))).all():
        raise ValueError("unexpected or missing effective-date token")
    approx = clean.str.endswith("*")
    parsed = pd.to_datetime(clean.str.rstrip("*").replace("", pd.NA), errors="raise")
    return parsed, approx


def compare(lawcal: pd.DataFrame, john: pd.DataFrame, dates=DATES) -> dict:
    """Compare source sets on requested local calendar dates, preserving uncertainty."""
    if not {"symbol", "cik", "date_added", "date_removed", "created_at"} <= set(lawcal):
        raise ValueError("lawcal required fields missing")
    if not {"ticker", "start", "end"} <= set(john):
        raise ValueError("Johnbrick required fields missing")
    law = lawcal.copy()
    source = john.copy()
    if law.symbol.isna().any() or source.ticker.isna().any():
        raise ValueError("missing symbol or ticker")
    law["added"], law["added_approx"] = _date_series(law.date_added, allow_blank=False)
    law["removed"], law["removed_approx"] = _date_series(law.date_removed, allow_blank=True)
    law["created"], created_approx = _date_series(law.created_at, allow_blank=False)
    if created_approx.any():
        raise ValueError("created_at cannot be an approximate token")
    source["start"] = pd.to_datetime(source.start, errors="raise")
    source["end"] = pd.to_datetime(source.end, errors="raise")
    if source.start.isna().any():
        raise ValueError("source interval start missing")
    results = []
    for text in dates:
        day = pd.Timestamp(text)
        if day < pd.Timestamp("2007-03-05") or day.tz is not None:
            raise ValueError("comparison date is outside lawcal history or is timezone-aware")
        source_active = source[(source.start <= day) & (source.end.isna() | (day < source.end))]
        effective = law[(law.added <= day) & (law.removed.isna() | (day < law.removed))]
        active = effective[effective.created <= day]
        j = set(source_active.ticker.astype(str))
        l = set(active.symbol.astype(str))
        norm = lambda value: value.replace(".", "-")
        j_norm = {norm(value) for value in j}
        l_norm = {norm(value) for value in l}
        j_dupes = source_active.loc[source_active.ticker.duplicated(keep=False), "ticker"].astype(str)
        l_dupes = active.loc[active.symbol.duplicated(keep=False), "symbol"].astype(str)
        j_collisions = sorted(n for n in j_norm if sum(norm(x) == n for x in j) > 1)
        l_collisions = sorted(n for n in l_norm if sum(norm(x) == n for x in l) > 1)
        matched = active[active.symbol.isin(j)]
        matched_ciks = matched.cik.fillna("").astype(str).str.strip()
        multiple_ciks = sorted(set(matched_ciks[matched_ciks.ne("") & matched_ciks.duplicated(keep=False)]))
        results.append({
            "date": text,
            "johnbrick_rows": len(source_active), "johnbrick_unique_labels": len(j),
            "lawcal_rows": len(active), "lawcal_unique_symbols": len(l),
            "lawcal_effective_but_created_later": int((effective.created > day).sum()),
            "lawcal_active_approx_added_or_removed": int((active.added_approx | active.removed_approx).sum()),
            "lawcal_missing_cik_active": int(active.cik.fillna("").astype(str).str.strip().eq("").sum()),
            "exact_match_count": len(j & l), "johnbrick_only_exact": sorted(j - l),
            "lawcal_only_exact": sorted(l - j),
            "normalized_dot_dash_match_count": len(j_norm & l_norm),
            "johnbrick_only_normalized": sorted(j_norm - l_norm),
            "lawcal_only_normalized": sorted(l_norm - j_norm),
            "johnbrick_duplicate_active_labels": sorted(set(j_dupes)),
            "lawcal_duplicate_active_symbols": sorted(set(l_dupes)),
            "johnbrick_dot_dash_collisions": j_collisions, "lawcal_dot_dash_collisions": l_collisions,
            "lawcal_cik_count_on_exact_matches": int(matched_ciks.ne("").sum()),
            "lawcal_distinct_ciks_on_exact_matches": int(matched_ciks[matched_ciks.ne("")].nunique()),
            "lawcal_repeated_ciks_on_exact_matches": multiple_ciks,
        })
    return {
        "comparison": "source labels only; not resolved permanent security identities",
        "source_interval_convention": "date_added/start inclusive, date_removed/end exclusive",
        "lawcal_created_at_filter": "created_at date <= comparison date; not proof of historical CIK publication",
        "normalization": "dot to dash only, a separate comparison; labels never relabelled",
        "snapshots": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lawcal", type=Path, default=LAWCAL)
    parser.add_argument("--john", type=Path, default=JOHN)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if _hash(args.lawcal) != LAWCAL_SHA256 or _hash(args.john) != JOHN_SHA256:
        raise ValueError("source hash mismatch: audit only applies to frozen inputs")
    law = pd.read_csv(args.lawcal, dtype="string", keep_default_na=False)
    john = pd.read_parquet(args.john)
    receipt = compare(law, john)
    receipt["lawcal_sha256"] = LAWCAL_SHA256
    receipt["johnbrick_sha256"] = JOHN_SHA256
    result = json.dumps(receipt, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(result)
    print(result, end="")


if __name__ == "__main__":
    main()
