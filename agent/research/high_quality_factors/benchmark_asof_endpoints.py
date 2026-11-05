"""Reproducible, bounded synthetic benchmark for as-of factor and auditor.

Prepare once using the pre-change implementation, then run `factor` and `audit`
in separate fresh processes before and after a change. The unchanged fixture's
hashes and all outputs are checked each time. This measures only a small
in-memory component, not full-US capacity or historical account economics.
"""

import argparse
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from research.high_quality_factors.asof_momentum import momentum_252_21_asof
from research.high_quality_factors.asof_signal_audit import audit_asof_signals
from research.high_quality_factors.research_runner import _frame_hash, _frozen_signals, _json_hash


def _context(ids=20):
    calendar = pd.DatetimeIndex(xcals.get_calendar("XNYS", start="2004-01-01", end="2026-01-02").schedule["close"])
    names = [f"S{i:03}" for i in range(ids)]
    eligible = pd.DataFrame(True, index=calendar, columns=names, dtype="boolean")
    signals = list(_frozen_signals(calendar))
    return calendar, eligible, signals


def _setup(ids=20):
    calendar, eligible, signals = _context(ids)
    names = list(eligible.columns)
    rows = len(calendar)
    timestamps = pd.to_datetime(np.tile(calendar.asi8, ids), utc=True)
    times = np.tile(np.arange(rows), ids)
    rates = np.repeat(.0001 + np.arange(ids) * .00001, rows)
    data = pd.DataFrame({"id": np.repeat(names, rows), "price_date": timestamps,
                         "known_at": timestamps, "revision_id": "initial", "state": "value",
                         "adjusted_close": 100. * np.exp(times * rates)})
    revisions = data.iloc[::109].copy()
    revisions["known_at"] += pd.Timedelta(days=3)
    revisions["revision_id"] = "revision"
    revisions["adjusted_close"] *= 1.001
    conflicts = revisions.iloc[::15].copy()
    conflicts["revision_id"] = "same_instant_conflict"
    data = pd.concat([data, revisions, conflicts], ignore_index=True)
    return data, calendar, eligible, signals


def _hashes(output):
    return {"scores": _frame_hash(output.scores), "reasons": _frame_hash(output.reasons),
            "observations": _frame_hash(output.observations)}


def _max_rss_bytes():
    size = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(size if sys.platform == "darwin" else size * 1024)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "factor", "audit"))
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    if args.mode == "prepare":
        args.fixture.mkdir()
        versions, calendar, eligible, signals = _setup()
        output = momentum_252_21_asof(versions, calendar, eligible, signals)
        audit = audit_asof_signals(versions, calendar, eligible, signals, output.scores,
                                   output.reasons, output.observations)
        versions.to_parquet(args.fixture / "versions.parquet")
        output.scores.to_parquet(args.fixture / "scores.parquet")
        output.reasons.to_parquet(args.fixture / "reasons.parquet")
        output.observations.to_parquet(args.fixture / "observations.parquet")
        meta = {"ids": len(eligible.columns), "sessions": len(calendar), "signals": len(signals),
                "version_rows": len(versions), "input_sha256": _frame_hash(versions),
                "output_sha256": _hashes(output), "audit_sha256": _json_hash(audit),
                "warning": "synthetic fixture only; not a full-US capacity or return test"}
        (args.fixture / "fixture.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
        print(json.dumps(meta, sort_keys=True))
        return

    meta = json.loads((args.fixture / "fixture.json").read_text())
    versions = pd.read_parquet(args.fixture / "versions.parquet")
    if _frame_hash(versions) != meta["input_sha256"]:
        raise ValueError("benchmark fixture input differs from frozen synthetic data")
    calendar, eligible, signals = _context(meta["ids"])
    if args.mode == "audit":
        scores = pd.read_parquet(args.fixture / "scores.parquet")
        reasons = pd.read_parquet(args.fixture / "reasons.parquet")
        observations = pd.read_parquet(args.fixture / "observations.parquet")
        observed = {"scores": _frame_hash(scores), "reasons": _frame_hash(reasons),
                    "observations": _frame_hash(observations)}
        if observed != meta["output_sha256"]:
            raise ValueError("benchmark fixture outputs differ")
    before_rss = _max_rss_bytes()
    start = perf_counter()
    if args.mode == "factor":
        output = momentum_252_21_asof(versions, calendar, eligible, signals)
    else:
        audit = audit_asof_signals(versions, calendar, eligible, signals, scores, reasons, observations)
    elapsed = perf_counter() - start
    peak_rss = _max_rss_bytes()
    if args.mode == "factor" and _hashes(output) != meta["output_sha256"]:
        raise ValueError("factor output differs from frozen baseline")
    if args.mode == "audit" and _json_hash(audit) != meta["audit_sha256"]:
        raise ValueError("auditor outcome differs from frozen baseline")
    print(json.dumps({"component": args.mode, "seconds": round(elapsed, 3), "peak_rss_bytes": peak_rss,
                      "peak_rss_growth_bytes": max(0, peak_rss - before_rss),
                      "version_rows": meta["version_rows"], "ids": meta["ids"],
                      "signals": meta["signals"], "fixture_output_match": True}, sort_keys=True))


if __name__ == "__main__":
    main()
