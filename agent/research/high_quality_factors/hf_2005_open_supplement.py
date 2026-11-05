"""Retrospective source-label coverage; never an account or signal input."""
from __future__ import annotations

import collections
import importlib.metadata
import json
import math
import platform
import sys
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow
import pyarrow.dataset as ds

from research.high_quality_factors.hf_2005_download import DATA, MANIFEST, MONTHS, REV, ROOT, sha

SP = ROOT / "data" / "sp500_20261031"
EXPECTED = {"prices.parquet": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
            "membership_intervals.parquet": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
            "no_trade_days.csv": "e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1"}
PROTOCOL = ROOT / "HF_2005_OPEN_SUPPLEMENT_PROTOCOL.md"


def daily_category(value, present: bool) -> str:
    if not present:
        return "absent_row"
    if value is None or pd.isna(value):
        return "missing_open"
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating, str, bytes)):
        return "invalid_type"
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return "invalid_type"
    if not math.isfinite(number):
        return "nonfinite_open"
    return "positive_open" if number > 0 else "nonpositive_open"


def minute_category(rows: list[tuple]) -> str:
    if not rows:
        return "no_bar"
    if len(rows) != 1:
        return "duplicate_bar"
    opened, volume = rows[0]
    if daily_category(opened, True) != "positive_open" or daily_category(volume, True) != "positive_open":
        return "unique_invalid"
    return "unique_valid"


def count_pairs(active: list[str], daily: pd.DataFrame, minute: pd.DataFrame | None,
                flags: set[str]) -> dict:
    """Cross-tab every active exact label without selecting on future prices."""
    if len(active) != len(set(active)) or any(not isinstance(x, str) or not x for x in active):
        raise ValueError("membership labels must be nonempty and unique")
    if daily.ticker.duplicated().any():
        raise ValueError("duplicate daily source label/day")
    dmap = {r.ticker: r for r in daily.itertuples(index=False)}
    mmap: dict[str, list[tuple]] = collections.defaultdict(list)
    if minute is not None:
        for r in minute.itertuples(index=False):
            mmap[r.ticker].append((r.open, r.volume))
    matrix = collections.Counter()
    records = []
    for ticker in sorted(active):
        row = dmap.get(ticker)
        dc = daily_category(row.open if row is not None else None, row is not None)
        bars = mmap.get(ticker, [])
        mc = minute_category(bars) if minute is not None else "shard_unavailable"
        matrix[(dc, mc)] += 1
        # Preserve diagnostics, not a proposed replacement price or security join.
        observed = None if mc != "unique_valid" else float(bars[0][0])
        daily_open = float(row.open) if dc == "positive_open" else None
        records.append({"ticker": ticker, "daily_open_category": dc,
                        "daily_open": daily_open,
                        "daily_source": str(row.source) if row is not None and pd.notna(row.source) else None,
                        "daily_no_trade_flag": ticker in flags,
                        "minute_category": mc, "minute_open": observed,
                        "minute_open_rows": None if minute is None else len(bars)})
    return {"members": len(active),
            "daily_categories": dict(collections.Counter(x["daily_open_category"] for x in records)),
            "minute_categories": dict(collections.Counter(x["minute_category"] for x in records)),
            "cross_tab": [{"daily": d, "minute": m, "count": n} for (d, m), n in sorted(matrix.items())],
            "source_labels": records}


def main(output: Path) -> None:
    if importlib.metadata.version("exchange_calendars") != "4.13.2":
        raise ValueError("requires exchange_calendars 4.13.2")
    source_before = {n: sha(SP / n) for n in EXPECTED}
    if source_before != EXPECTED:
        raise ValueError("S&P data hash mismatch")
    manifest_hash, protocol_hash, code_hash = sha(MANIFEST), sha(PROTOCOL), sha(Path(__file__))
    manifest = json.loads(MANIFEST.read_text())
    if (manifest.get("source_revision") != REV or set(manifest.get("files", {})) != set(MONTHS)
            or manifest.get("protocol_sha256") != protocol_hash):
        raise ValueError("unexpected input manifest or protocol")
    intervals = pd.read_parquet(SP / "membership_intervals.parquet")
    daily_ds = ds.dataset(SP / "prices.parquet", format="parquet")
    flag_frame = pd.read_csv(SP / "no_trade_days.csv", parse_dates=["date"])
    cal = xcals.get_calendar("XNYS", start="2005-01-01", end="2006-01-15")
    sessions = pd.DatetimeIndex(cal.schedule.index)
    signal_idx = [i for i in range(len(sessions) - 1) if sessions[i].year == 2005
                  and sessions[i].month != sessions[i + 1].month]
    if len(signal_idx) != 12:
        raise ValueError("incomplete signal calendar")
    result = []
    files = {}
    for i in signal_idx:
        signal, nxt = sessions[i], sessions[i + 1]
        active = sorted(intervals.loc[(intervals.start <= signal) &
                        (intervals.end.isna() | (signal < intervals.end)), "ticker"])
        daily = daily_ds.to_table(columns=["ticker", "open", "source"],
            filter=(ds.field("date") == nxt.to_pydatetime()) & ds.field("ticker").isin(active)).to_pandas()
        flag = set(flag_frame.loc[flag_frame.date.eq(nxt), "ticker"])
        start = cal.session_open(nxt)
        month = nxt.strftime("%Y-%m")
        path = DATA / f"{month}.parquet"
        spec = manifest["files"][month]
        if not path.exists():
            minute, state = None, "missing"
        elif path.stat().st_size != spec["bytes"] or sha(path) != spec["sha256"]:
            minute, state = None, "hash_or_size_mismatch"
        else:
            minute_ds = ds.dataset(path, format="parquet")
            minute = minute_ds.to_table(columns=["ticker", "open", "volume"],
                filter=(ds.field("timestamp") == start.to_pydatetime()) & ds.field("ticker").isin(active)).to_pandas()
            state = "verified"
        files[month] = {"status": state, "expected_sha256": spec["sha256"], "bytes": spec["bytes"], "url": spec["url"]}
        result.append({"signal_date": signal.date().isoformat(), "next_session": nxt.date().isoformat(),
                       "session_open_utc": start.isoformat(), "shard_month": month,
                       **count_pairs(active, daily, minute, flag)})
        print(f"audited {signal.date()} -> {nxt.date()} shard={state}", flush=True)
    if {n: sha(SP / n) for n in EXPECTED} != source_before or sha(MANIFEST) != manifest_hash or sha(PROTOCOL) != protocol_hash or sha(Path(__file__)) != code_hash:
        raise ValueError("input, manifest, protocol or code changed during calculation")
    for month, entry in files.items():
        if entry["status"] == "verified" and sha(DATA / f"{month}.parquet") != entry["expected_sha256"]:
            raise ValueError(f"minute input changed during calculation: {month}")
    totals = collections.Counter()
    for record in result:
        for cell in record["cross_tab"]:
            totals[(cell["daily"], cell["minute"])] += cell["count"]
    complete = all(entry["status"] == "verified" for entry in files.values())
    receipt = {"status": "NOT_ADMITTED_DATA_ONLY" if complete else "UNKNOWN_INCOMPLETE_DOWNLOAD",
               "source_revision": REV, "protocol_sha256": protocol_hash, "manifest_sha256": manifest_hash,
               "audit_code_sha256": code_hash, "source_hashes": EXPECTED, "shards": files,
               "calendar": "exchange_calendars 4.13.2 XNYS", "runtime": {"python": platform.python_version(),
               "pandas": pd.__version__, "pyarrow": pyarrow.__version__},
               "months": result,
               "total_members": sum(r["members"] for r in result),
               "total_cross_tab": [{"daily": d, "minute": m, "count": n} for (d, m), n in sorted(totals.items())],
               "limitations": ["No identity or timestamp provenance is established by exact label matching.",
                               "Bar presence does not establish tradeability or fill; no prices are admitted.",
                               "Publisher rights, adjustments, data completeness and release vintage are unresolved."]}
    output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"status": receipt["status"], "total_members": receipt["total_members"],
                      "total_cross_tab": receipt["total_cross_tab"]}), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: hf_2005_open_supplement.py OUTPUT.json")
    main(Path(sys.argv[1]))
