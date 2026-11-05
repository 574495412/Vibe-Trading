"""Frozen aggregate arithmetic check; never an account or stock-level backtest."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "open_source_ap"
REVISION = "ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40"
BASE = f"https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/{REVISION}"
INPUTS = {
    "PredictorPortsFull.parquet": {
        "sha256": "76599d94beab94cc8973d8a126e8efbed98ee79f677738c55b2389f17387ba96",
        "bytes": 18651119,
        "url": BASE + "/Portfolios/Full%20Sets%20OP/PredictorPortsFull.parquet",
        "retrieved_at": "2026-11-03T00:57:36+08:00",
    },
    "PredictorLSretWide.parquet": {
        "sha256": "fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58",
        "bytes": 1439671,
        "url": BASE + "/Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet",
        "retrieved_at": "2026-11-03T00:57:38+08:00",
    },
    "SignalDoc.csv": {
        "sha256": "0ceb11020c2138c2477b732948beaac2e67ccaad8428753e3a79af2bb5ea0178",
        "url": BASE + "/SignalDoc.csv",
        "retrieved_at": "previously recorded in open_source_ap_audit/receipt.json",
    },
}
TOLERANCE_PP = 1e-8
SERIES = ("01", "10", "LS", "wide")


def verify_inputs(data: Path) -> None:
    for name, spec in INPUTS.items():
        path = data / name
        if not path.is_file():
            raise ValueError(f"missing input: {name}")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError(f"hash mismatch: {name}")
        if "bytes" in spec and len(raw) != spec["bytes"]:
            raise ValueError(f"length mismatch: {name}")


def verify_metadata(path: Path) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["Acronym"] == "Mom12m"]
    if len(rows) != 1:
        raise ValueError("Mom12m documentation must be unique")
    row = rows[0]
    expected = {"Authors": "Jegadeesh and Titman", "Year": "1993", "Sign": "1.0",
                "Stock Weight": "EW", "LS Quantile": "0.1", "Portfolio Period": "3.0",
                "Start Month": "6.0"}
    if any(row.get(k) != v for k, v in expected.items()):
        raise ValueError("unexpected Mom12m portfolio metadata")
    return expected


def read_parquet(path: Path, cols: list[str], filters=None) -> pd.DataFrame:
    table = pq.read_table(path, columns=cols, filters=filters)
    # Arrow distinguishes nulls from non-null IEEE NaN, unlike pandas.
    for col in ("ret", "Mom12m"):
        if col in table.column_names:
            arr = table[col]
            bad = pc.and_(pc.is_valid(arr), pc.invert(pc.is_finite(arr)))
            if pc.any(pc.fill_null(bad, False)).as_py():
                raise ValueError(f"non-finite non-null {col}")
    return table.to_pandas()


def evaluate(long: pd.DataFrame, wide: pd.DataFrame, months=None) -> dict:
    """Calculate frozen monthly comparisons and summaries from publisher rows."""
    long = long.copy()
    wide = wide.copy()
    if set(long["signalname"].dropna()) != {"Mom12m"} or long["signalname"].isna().any():
        raise ValueError("long file must contain only Mom12m")
    valid_labels = {f"{i:02d}" for i in range(1, 11)} | {"LS"}
    if long["port"].isna().any() or not set(long["port"]).issubset(valid_labels):
        raise ValueError("unexpected portfolio label")
    for df in (long, wide):
        df["date"] = pd.to_datetime(df["date"], errors="raise")
        if df["date"].isna().any():
            raise ValueError("missing date")
        df["month"] = df["date"].dt.to_period("M")
    if long.duplicated(["port", "month"]).any() or wide.duplicated(["month"]).any():
        raise ValueError("duplicate portfolio/month")
    for frame, column in ((long, "ret"), (wide, "Mom12m")):
        for value in frame[column]:
            if pd.notna(value) and (isinstance(value, bool) or not math.isfinite(float(value))):
                raise ValueError("nonfinite return")
    lm = {(r.port, r.month): (r.date, r.ret) for r in long.itertuples() if r.port in SERIES[:3]}
    wm = {r.month: (r.date, r.Mom12m) for r in wide.itertuples()}
    months = pd.period_range("2005-01", "2025-12", freq="M") if months is None else months
    records = []
    for month in months:
        month = pd.Period(month, freq="M")
        pairs = {s: (wm.get(month) if s == "wide" else lm.get((s, month))) for s in SERIES}
        vals = {s: (float(pair[1]) if pair is not None and pd.notna(pair[1]) else None)
                for s, pair in pairs.items()}
        dates = {s: (pair[0].date().isoformat() if pair is not None else None) for s, pair in pairs.items()}
        missing = [s for s in SERIES if vals[s] is None]
        present_dates = [date for date in dates.values() if date is not None]
        mismatched_dates = len(set(present_dates)) > 1
        spread_diff = None if any(vals[s] is None for s in ("01", "10", "LS")) else vals["LS"] - (vals["10"] - vals["01"])
        wide_diff = None if any(vals[s] is None for s in ("wide", "LS")) else vals["wide"] - vals["LS"]
        bad = mismatched_dates or any(x is not None and abs(x) > TOLERANCE_PP for x in (spread_diff, wide_diff))
        status = "FAIL" if bad else ("UNKNOWN" if missing else "PASS")
        records.append({"month": str(month), "dates": dates, "returns_percent": vals,
                        "missing": missing, "date_mismatch": mismatched_dates,
                        "spread_difference_pp": spread_diff, "wide_difference_pp": wide_diff,
                        "status": status})
    if len({r["month"] for r in records}) != len(records):
        raise ValueError("duplicate expected month")

    def summarize(part):
        ret = {"months_expected": len(part), "status_counts": {s: sum(r["status"] == s for r in part)
                                                                 for s in ("PASS", "UNKNOWN", "FAIL")}}
        for name in SERIES:
            vals = [r["returns_percent"][name] for r in part if r["returns_percent"][name] is not None]
            mean = math.fsum(vals) / len(vals) if vals else None
            ret[name] = {"observed": len(vals), "missing": len(part) - len(vals),
                         "mean_monthly_percent": mean,
                         "annualized_arithmetic_percent": 12 * mean if mean is not None else None}
        return ret

    years = {str(y): summarize([r for r in records if int(r["month"][:4]) == y]) for y in range(2005, 2026)}
    periods = {label: summarize([r for r in records if lo <= int(r["month"][:4]) <= hi])
               for label, lo, hi in (("2005-2017", 2005, 2017), ("2018-2021", 2018, 2021),
                                     ("2022-2025", 2022, 2025))}
    status = "FAIL" if any(r["status"] == "FAIL" for r in records) else (
        "UNKNOWN" if any(r["status"] == "UNKNOWN" for r in records) else "PASS")
    return {"status": status, "months": records, "years": years, "periods": periods}


def main() -> None:
    verify_inputs(DATA)
    meta = verify_metadata(DATA / "SignalDoc.csv")
    long = read_parquet(DATA / "PredictorPortsFull.parquet", ["signalname", "port", "date", "ret"],
                        filters=[("signalname", "==", "Mom12m")])
    wide = read_parquet(DATA / "PredictorLSretWide.parquet", ["date", "Mom12m"])
    result = evaluate(long, wide)
    output = {"purpose": "publisher aggregate arithmetic; not account return or stock-level replication",
              "protocol": "OPEN_SOURCE_AP_PORTFOLIO_PROTOCOL.md", "data_revision": REVISION,
              "units": "percent per month", "absolute_tolerance_percentage_points": TOLERANCE_PP,
              "inputs": INPUTS, "metadata": meta,
              "software": {"python": platform.python_version(), "pandas": pd.__version__, "pyarrow": pa.__version__},
              **result}
    (ROOT / "OPEN_SOURCE_AP_PORTFOLIO_RECEIPT.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    lines = ["# OpenSourceAP Mom12m publisher portfolio arithmetic", "",
             f"Arithmetic check: **{result['status']}**. Monthly figures are publisher-reported aggregate percentage returns; "
             "this is not the project's factor or account backtest.", "",
             "| Window | Months PASS / UNKNOWN / FAIL | Low 01 | High 10 | LS | Wide LS |",
             "|---|---:|---:|---:|---:|---:|"]
    for name, d in list(result["periods"].items()) + list(result["years"].items()):
        counts = d["status_counts"]
        def fmt(key):
            item = d[key]
            val = item["annualized_arithmetic_percent"]
            return f"{val:.4f}% ({item['observed']}/{d['months_expected']})" if val is not None else "UNKNOWN"
        lines.append(f"| {name} | {counts['PASS']} / {counts['UNKNOWN']} / {counts['FAIL']} | "
                     + " | ".join(fmt(key) for key in SERIES) + " |")
    lines += ["", "Table entries are 12 times the observed monthly arithmetic mean, with observed/expected "
              "month counts. The 2022–2025 figure is an annualized arithmetic long-short spread, not an "
              "account return, and cannot be compared directly to the project's long-only cash account. "
              "Transaction and borrow costs are not supplied here: net returns are unknown. No compounding "
              "or fill model is implied. See the JSON receipt for every "
              "month, mismatches, missing inputs, sources and hashes. Both files are generated from the same "
              "publisher pipeline; agreement is not independent replication.", "",
              "Reproduce offline with pandas and pyarrow pinned in `open_source_ap_portfolio_requirements.txt`: "
              "`python "
              "agent/research/high_quality_factors/open_source_ap_portfolio_reference.py`. "
              "The independent check is `python agent/research/high_quality_factors/"
              "open_source_ap_portfolio_crosscheck.py`. Inputs are hash-checked before calculation. "
              "The protocol and limitations are in "
              "[OPEN_SOURCE_AP_PORTFOLIO_PROTOCOL.md](OPEN_SOURCE_AP_PORTFOLIO_PROTOCOL.md)."]
    (ROOT / "OPEN_SOURCE_AP_PORTFOLIO_RESULTS.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"status": result["status"], "months": len(result["months"]),
                      "status_counts": {s: sum(r["status"] == s for r in result["months"])
                                        for s in ("PASS", "UNKNOWN", "FAIL")}}))


if __name__ == "__main__":
    main()
