"""Retrospective label coverage, not an identity mapping or account input."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import importlib.metadata
import json
import math
import platform
import re
import sys

import exchange_calendars as xcals
import pandas as pd
import pyarrow
import pyarrow.dataset as ds

from research.high_quality_factors.hf_2005_download import DATA, MANIFEST, ROOT, sha

UPSTREAM = ROOT / "HF_2005_OPEN_SUPPLEMENT_RECEIPT.json"
PROTOCOL = ROOT / "HF_2005_LABEL_DIAGNOSTIC_PROTOCOL.md"
SP = ROOT / "data" / "sp500_20261031"
PINNED = {
    UPSTREAM: "a739458a6066f50cefd08bed8e30d4f34da271e411b277a196af1c94564e4c3b",
    MANIFEST: "f71a2caa0f245fd34e7d518d7594f038f27ccf945ffe1b34945a6692471bc83f",
    PROTOCOL: "d3598bdb1428f6b105161c78dde290b0c2a2f39fda6c28cf8faeffa5b499bdbf",
    SP / "prices.parquet": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
    SP / "membership_intervals.parquet": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
    SP / "no_trade_days.csv": "e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1",
}


def variants(label: str) -> tuple[str, ...]:
    """Text-only candidates, with no assumption of identity."""
    base = re.sub(r"-\d{6}$", "", label)
    candidates = {base, base.replace(".", "-"), base.replace("-", ".")}
    candidates.discard(label)
    candidates.discard("")
    return tuple(sorted(candidates))


def snapshot(frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    """Describe existing rows for exactly one source label on one local day."""
    if frame.empty:
        return {"rows_day": 0, "rows_open": 0, "rows_regular_later": 0,
                "open_positive_unique": False, "first_regular": None}
    opening = frame[frame.timestamp == start]
    later = frame[(frame.timestamp > start) & (frame.timestamp < end)]
    regular = frame[(frame.timestamp >= start) & (frame.timestamp < end)].sort_values("timestamp")
    valid = False
    if len(opening) == 1:
        row = opening.iloc[0]
        try:
            valid = all(math.isfinite(float(x)) and float(x) > 0 for x in (row['open'], row['volume']))
        except (TypeError, ValueError, OverflowError):
            pass
    return {"rows_day": len(frame), "rows_open": len(opening),
            "rows_regular_later": len(later), "open_positive_unique": valid,
            "first_regular": None if regular.empty else regular.iloc[0].timestamp.isoformat()}


def verify() -> dict:
    for path, expected in PINNED.items():
        if sha(path) != expected:
            raise ValueError(f"input hash mismatch: {path.name}")
    manifest = json.loads(MANIFEST.read_text())
    for month, entry in manifest["files"].items():
        file = DATA / f"{month}.parquet"
        if file.stat().st_size != entry["bytes"] or sha(file) != entry["sha256"]:
            raise ValueError(f"minute shard differs: {month}")
    return manifest


def main(output: Path):
    if importlib.metadata.version("exchange_calendars") != "4.13.2":
        raise ValueError("requires exchange_calendars 4.13.2")
    manifest = verify()
    upstream = json.loads(UPSTREAM.read_text())
    if len(upstream["months"]) != 12:
        raise ValueError("unexpected signal month count")
    calendar = xcals.get_calendar("XNYS", start="2005-01-01", end="2006-01-15")
    all_rows, special = [], []
    for month in upstream["months"]:
        records = month["source_labels"]
        active = {x["ticker"] for x in records}
        gaps = [x for x in records if x["daily_open_category"] != "positive_open"]
        if len(active) != len(records) or len(active) != 500:
            raise ValueError("invalid member labels")
        day = pd.Timestamp(month["next_session"])
        start, end = calendar.session_open(day), calendar.session_close(day)
        if start.isoformat() != month["session_open_utc"]:
            raise ValueError("open differs from fixed baseline")
        local_start = day.tz_localize("America/New_York").tz_convert("UTC")
        local_end = (day + pd.Timedelta(days=1)).tz_localize("America/New_York").tz_convert("UTC")
        alias_owners = defaultdict(set)
        for record in records:
            for variant in variants(record["ticker"]):
                alias_owners[variant].add(record["ticker"])
        gap_aliases = {v for record in gaps for v in variants(record["ticker"])}
        labels = {x["ticker"] for x in gaps} | gap_aliases | {"LEH", "LEHMQ"}
        path = DATA / f"{month['shard_month']}.parquet"
        data = ds.dataset(path, format="parquet").to_table(
            columns=["ticker", "timestamp", "open", "volume"],
            filter=(ds.field("timestamp") >= local_start.to_pydatetime()) &
                   (ds.field("timestamp") < local_end.to_pydatetime()) & ds.field("ticker").isin(sorted(labels))
        ).to_pandas()
        if data["ticker"].isna().any() or data["timestamp"].isna().any():
            raise ValueError("null identifier or timestamp")
        groups = {key: value for key, value in data.groupby("ticker", sort=False)}
        empty = data.iloc[:0]
        for original in gaps:
            label = original["ticker"]
            same = snapshot(groups.get(label, empty), start, end)
            if (same["open_positive_unique"] != (original["minute_category"] == "unique_valid")
                    or same["rows_open"] != original["minute_open_rows"]):
                raise ValueError("existing receipt and raw source disagree")
            aliases = []
            for alias in variants(label):
                aliases.append({"candidate": alias,
                                "matches_other_active_label": alias in active,
                                "shared_by_active_labels": len(alias_owners[alias]) > 1,
                                **snapshot(groups.get(alias, empty), start, end)})
            all_rows.append({"signal_date": month["signal_date"], "next_session": month["next_session"],
                             "ticker": label, "daily_category": original["daily_open_category"],
                             "same_label": same, "candidate_text_variants": aliases})
        special.append({"signal_date": month["signal_date"], "next_session": month["next_session"],
                        "vendor_label_active": "LEHMQ-201203" in active,
                        "LEH": snapshot(groups.get("LEH", empty), start, end),
                        "LEHMQ": snapshot(groups.get("LEHMQ", empty), start, end)})
        print(f"checked {month['next_session']} gaps={len(gaps)}", flush=True)
    if len(all_rows) != 1579:
        raise ValueError("unexpected missing daily-open pair count")
    counts = Counter()
    for row in all_rows:
        same, aliases = row["same_label"], row["candidate_text_variants"]
        counts["pairs"] += 1
        counts["same_label_positive_unique_open"] += same["open_positive_unique"]
        counts["same_label_day_present"] += same["rows_day"] > 0
        counts["same_label_regular_later"] += same["rows_regular_later"] > 0
        counts["variant_available"] += bool(aliases)
        counts["variant_day_present"] += any(a["rows_day"] > 0 for a in aliases)
        counts["variant_open_positive_unique"] += any(a["open_positive_unique"] for a in aliases)
        counts["variant_open_positive_unique_no_observed_collision"] += any(
            a["open_positive_unique"] and not a["matches_other_active_label"]
            and not a["shared_by_active_labels"] for a in aliases)
        counts["variant_collision_with_active_label"] += any(a["matches_other_active_label"] for a in aliases)
    verify()
    result = {"status": "DIAGNOSTIC_ONLY_NOT_ADMITTED", "protocol_sha256": sha(PROTOCOL),
              "code_sha256": sha(Path(__file__)), "upstream_sha256": sha(UPSTREAM),
              "source_sha256": {str(p.name): h for p, h in PINNED.items()},
              "shard_sha256": {m: e["sha256"] for m, e in manifest["files"].items()},
              "runtime": {"python": platform.python_version(), "pandas": pd.__version__,
                          "pyarrow": pyarrow.__version__, "exchange_calendars": xcals.__version__},
              "counts": dict(counts), "months": special, "pairs": all_rows,
              "limitations": ["Text variants are not verified security identities or permissible price joins.",
                              "Matching bars do not establish tradeability, fills or historical vendor vintage.",
                              "No factor, account, or return outcome was calculated."]}
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result["counts"], sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: hf_2005_label_diagnostic.py OUTPUT.json")
    main(Path(sys.argv[1]))
