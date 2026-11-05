"""Compare split-unadjusted Yahoo open candidates to a separate 2007 archive.

Data-quality research only; candidates are not traded, selected, or admitted.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import tarfile
from pathlib import Path, PurePosixPath

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import exchange_calendars as xcals

from research.high_quality_factors.cmu_open_coverage_audit import (
    CMU, EXPECTED, MEMBERSHIP, PRICES, ROOT, SYMBOLS, file_hash, parse_rows,
)


def positive(value):
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating)):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def pair_audit(pairs: pd.DataFrame, splits: pd.DataFrame, cmu: dict) -> dict:
    """Count all comparison outcomes; no missing price is coerced or repaired."""
    required = {"signal", "next", "ticker", "open", "source"}
    if not required <= set(pairs) or not {"date", "ticker", "stock_splits"} <= set(splits):
        raise ValueError("missing columns")
    if pairs.duplicated(["signal", "ticker"]).any() or splits.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate ticker/date or signal ticker")
    events = {}
    for r in splits.itertuples(index=False):
        # A boolean/complex sentinel is invalid even when it compares equal to
        # 0 or 1. Source parquet is typed float; retain fail-closed behavior for
        # direct callers. Null/zero/one does not prove complete event coverage.
        if isinstance(r.stock_splits, (bool, np.bool_, complex, np.complexfloating)):
            events.setdefault(r.ticker, []).append((pd.Timestamp(r.date), None))
            continue
        if pd.isna(r.stock_splits):
            continue
        try:
            ratio = float(r.stock_splits)
        except (TypeError, ValueError, OverflowError):
            ratio = float("nan")
        if ratio in (0.0, 1.0):
            continue
        events.setdefault(r.ticker, []).append((pd.Timestamp(r.date), positive(ratio)))
    records = []
    for r in pairs.sort_values(["signal", "ticker"]).itertuples(index=False):
        nxt = pd.Timestamp(r.next)
        op = positive(r.open)
        anchor = positive(cmu.get((r.ticker, nxt.date().isoformat())))
        future = [(day, ratio) for day, ratio in events.get(r.ticker, ()) if day > nxt]
        invalid = any(ratio is None for _, ratio in future)
        factor = math.prod(ratio for _, ratio in future if ratio is not None)
        if not math.isfinite(factor) or factor <= 0:
            invalid = True
        candidate = op * factor if op is not None and not invalid else None
        if candidate is not None and (not math.isfinite(candidate) or candidate <= 0):
            candidate, invalid = None, True
        comparable = (r.source == "yahoo" and op is not None and anchor is not None and candidate is not None)
        before = math.isclose(op, anchor, rel_tol=.01, abs_tol=.01) if comparable else None
        after = math.isclose(candidate, anchor, rel_tol=.01, abs_tol=.01) if comparable else None
        records.append({"year": int(pd.Timestamp(r.signal).year), "ticker": r.ticker,
                        "date": nxt.date().isoformat(), "source": r.source if isinstance(r.source, str) else None,
                        "outside_cmu_archive_date_range": nxt.year > 2006,
                        "open_valid": op is not None, "cmu_valid": anchor is not None,
                        "later_split_count": len(future), "invalid_split": invalid,
                        "comparable": comparable, "before_agrees": before, "after_agrees": after,
                        "factor": factor if not invalid else None,
                        "open": op, "candidate": candidate, "cmu_open": anchor})

    def summarize(rs):
        comp = [r for r in rs if r["comparable"]]
        return {"source_member_pairs": len(rs),
                "source_counts": {str(s): sum(r["source"] == s for r in rs)
                                  for s in sorted({r["source"] for r in rs}, key=str)},
                "invalid_or_missing_open": sum(not r["open_valid"] for r in rs),
                "missing_cmu_open": sum(not r["cmu_valid"] for r in rs),
                "outside_cmu_archive_date_range": sum(r["outside_cmu_archive_date_range"] for r in rs),
                "invalid_later_split": sum(r["invalid_split"] for r in rs),
                "yahoo_both_positive_candidate_available": len(comp),
                "raw_stored_agrees": sum(r["before_agrees"] for r in comp),
                "candidate_agrees": sum(r["after_agrees"] for r in comp),
                "changed_from_disagreement_to_agreement": sum(not r["before_agrees"] and r["after_agrees"] for r in comp),
                "changed_from_agreement_to_disagreement": sum(r["before_agrees"] and not r["after_agrees"] for r in comp),
                "candidate_disagrees": sum(not r["after_agrees"] for r in comp)}

    result = {}
    for year in (2005, 2006):
        group = [r for r in records if r["year"] == year]
        result[str(year)] = {"all": summarize(group),
            "with_later_split": summarize([r for r in group if r["later_split_count"] > 0]),
            "without_observed_later_split": summarize([r for r in group if r["later_split_count"] == 0])}
    disagreements = [r for r in records if r["comparable"] and not r["after_agrees"]]
    return {"years": result,
            "field_meanings": {"later_split_count": "nonzero, nonunit source stock_splits values after the open; not verified share splits",
                               "with_later_split": "at least one such nonunit value, including invalid values",
                               "without_observed_later_split": "no such observed value; does not establish action completeness"},
            "candidate_disagreement_examples_first_20_by_date_label": disagreements[:20],
            "notes": ["Ticker equality does not verify security identity or tradability.",
                      "No source of corporate actions is proven exhaustive; no candidate price is admitted.",
                      "A nonunit source field is not necessarily a verified share split and cannot be booked as one.",
                      "CMU is a potentially survivor-biased sample from 2007, not ground truth."]}


def run() -> dict:
    paths = {"cmu_archive": CMU, "cmu_symbols": SYMBOLS, "john_prices": PRICES,
             "john_membership": MEMBERSHIP}
    if importlib.metadata.version("exchange_calendars") != "4.13.2":
        raise ValueError("exchange_calendars 4.13.2 required")
    if {k: file_hash(v) for k, v in paths.items()} != EXPECTED:
        raise ValueError("input hash mismatch")
    sessions = pd.DatetimeIndex(xcals.get_calendar("XNYS", start="2005-01-01", end="2007-01-10").schedule.index)
    loc = [i for i in range(len(sessions)-1) if sessions[i].year in (2005, 2006)
           and sessions[i].month != sessions[i+1].month]
    if len(loc) != 24:
        raise ValueError("unexpected signal dates")
    interval = pd.read_parquet(MEMBERSHIP)
    pairs = []
    for i in loc:
        day, nxt = sessions[i], sessions[i+1]
        active = interval.loc[(interval.start <= day) & (interval.end.isna() | (day < interval.end)), ["ticker"]].copy()
        if active.ticker.duplicated().any():
            raise ValueError("overlapping membership")
        active["signal"], active["next"] = day, nxt
        pairs.append(active)
    pairs = pd.concat(pairs, ignore_index=True)
    source = ds.dataset(PRICES, format="parquet")
    next_dates = sorted({sessions[i+1].to_pydatetime() for i in loc})
    frame = source.to_table(columns=["date", "ticker", "open", "source"],
                            filter=ds.field("date").isin(next_dates)).to_pandas()
    pairs = pairs.merge(frame.rename(columns={"date": "next"}), on=["next", "ticker"], how="left", validate="many_to_one")
    # Read the full future event series, not just the subset with price overlaps.
    splits = source.to_table(columns=["date", "ticker", "stock_splits"],
        filter=(ds.field("date") > pd.Timestamp("2005-01-01").to_pydatetime()) &
               (ds.field("stock_splits").is_valid()) & (ds.field("stock_splits") != 0) &
               (ds.field("stock_splits") != 1)).to_pandas()
    desired = {ticker: set(g.next.dt.strftime("%Y-%m-%d")) for ticker, g in pairs.groupby("ticker")}
    cmu, seen = {}, set()
    with tarfile.open(CMU, mode="r|gz") as archive:
        for item in archive:
            path = PurePosixPath(item.name)
            if not item.isfile() or len(path.parts) != 2 or path.parts[0] != "history" or path.suffix != ".csv":
                continue
            if path.stem not in desired:
                continue
            if path.stem in seen:
                raise ValueError("duplicate CMU ticker file")
            seen.add(path.stem)
            f = archive.extractfile(item)
            if f is None:
                raise ValueError("unreadable archive member")
            for day, value in parse_rows(f.read(), desired[path.stem]).items():
                if value is not None:
                    cmu[(path.stem, day)] = value
    result = pair_audit(pairs, splits, cmu)
    if {k: file_hash(v) for k, v in paths.items()} != EXPECTED:
        raise ValueError("input changed during audit")
    return {"status": "NOT_ADMITTED", "source_hashes": EXPECTED,
            "protocol_sha256": file_hash(ROOT / "YAHOO_OPEN_BASIS_PROTOCOL.md"),
            "script_sha256": file_hash(Path(__file__).resolve()),
            "calendar": "exchange_calendars 4.13.2 XNYS",
            "signal_and_next_sessions": [{"signal": sessions[i].date().isoformat(),
                                           "next": sessions[i+1].date().isoformat()} for i in loc],
            "audit": result}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    output = run()
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"status": output["status"], "years": output["audit"]["years"]}, indent=2))


if __name__ == "__main__":
    main()
