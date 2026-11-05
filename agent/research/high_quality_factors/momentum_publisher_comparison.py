"""Descriptive comparison of two pinned, non-identical publisher portfolios."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import re
import statistics
import zipfile

import pandas as pd
import pyarrow
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "open_source_ap"
PROTOCOL = ROOT / "MOMENTUM_PUBLISHER_COMPARISON_PROTOCOL.md"
PROTOCOL_HASH = "0952f8330ad11c4ac6ee29a1787cc12c6fd0cc8539f0a9ae061404d863d18c31"
INPUTS = {
    "F-F_Momentum_Factor_monthly_CSV.zip": {
        "sha256": "27ed60e5b2caa9ea334a261cddfa864a9926f6bf45e9677c95dfd835c5abb315",
        "bytes": 5603,
        "url": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip",
        "retrieved_at": "2026-11-03T01:09:47+08:00 (local file mtime; approximate)",
    },
    "PredictorLSretWide.parquet": {
        "sha256": "fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58",
        "bytes": 1439671,
        "url": "https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40/Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet",
        "retrieved_at": "see OPEN_SOURCE_AP_PORTFOLIO_RECEIPT.json",
    },
}
MISSING = {-99.99, -999.0}


def verify(path: Path, expected: str, size: int | None = None) -> bytes:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected or (size is not None and len(raw) != size):
        raise ValueError(f"pinned input mismatch: {path}")
    return raw


def parse_french(raw: bytes) -> tuple[dict[str, float | None], str]:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if names != ["F-F_Momentum_Factor.csv"]:
            raise ValueError("unexpected French archive contents")
        text = archive.read(names[0]).decode("utf-8-sig")
    if "202609 CRSP database" not in text:
        raise ValueError("French release vintage differs from 202609")
    rows = list(csv.reader(io.StringIO(text)))
    headers = [i for i, row in enumerate(rows) if [v.strip() for v in row] == ["", "Mom"]]
    # The publisher supplies a monthly table followed by a distinct annual
    # table with the same header. Only the first block is monthly data.
    if len(headers) != 2:
        raise ValueError("unexpected French monthly/annual headers")
    values = {}
    for row in rows[headers[0] + 1:]:
        if not row or all(not v.strip() for v in row):
            break
        if len(row) != 2 or not re.fullmatch(r"\d{6}", row[0].strip()):
            raise ValueError("malformed monthly French row")
        month = pd.Period(row[0].strip(), freq="M")
        key = str(month)
        if key in values:
            raise ValueError("duplicate French month")
        try:
            value = float(row[1].strip())
        except ValueError as exc:
            raise ValueError("invalid French value") from exc
        if not math.isfinite(value):
            raise ValueError("nonfinite French value")
        values[key] = None if value in MISSING else value
    if not values:
        raise ValueError("no French monthly data")
    return values, "\n".join(text.splitlines()).split("\n\n", 1)[0].strip()


def parse_openap(frame: pd.DataFrame) -> dict[str, float | None]:
    values = {}
    for day, raw in frame[["date", "Mom12m"]].itertuples(index=False, name=None):
        if pd.isna(day):
            raise ValueError("missing OpenSourceAP date")
        month = str(pd.Period(pd.Timestamp(day), freq="M"))
        if month in values:
            raise ValueError("duplicate OpenSourceAP month")
        if pd.isna(raw):
            values[month] = None
            continue
        if isinstance(raw, bool) or not math.isfinite(float(raw)):
            raise ValueError("invalid OpenSourceAP value")
        values[month] = None if float(raw) in MISSING else float(raw)
    return values


def compare(french: dict[str, float | None], openap: dict[str, float | None]) -> dict:
    months = [str(x) for x in pd.period_range("2005-01", "2025-12", freq="M")]
    rows = []
    for month in months:
        f, o = french.get(month), openap.get(month)
        paired = f is not None and o is not None
        rows.append({"month": month, "french_percent": f, "openap_percent": o,
                     "difference_pp": o - f if paired else None,
                     "missing": [name for name, value in (("french", f), ("openap", o)) if value is None]})

    def stats(records):
        valid = [r for r in records if not r["missing"]]
        a = [r["french_percent"] for r in valid]
        b = [r["openap_percent"] for r in valid]
        corr = None
        if len(valid) >= 2 and len(set(a)) > 1 and len(set(b)) > 1:
            corr = statistics.correlation(a, b)
        mean_f = statistics.fmean(a) if a else None
        mean_o = statistics.fmean(b) if b else None
        return {"expected": len(records), "paired": len(valid), "missing": len(records) - len(valid),
                "french_mean_monthly_percent": mean_f, "openap_mean_monthly_percent": mean_o,
                "french_annualized_arithmetic_percent": 12 * mean_f if mean_f is not None else None,
                "openap_annualized_arithmetic_percent": 12 * mean_o if mean_o is not None else None,
                "mean_difference_pp": statistics.fmean(r["difference_pp"] for r in valid) if valid else None,
                "pearson_correlation": corr,
                "sign_agreement": sum((x > 0) - (x < 0) == (y > 0) - (y < 0) for x, y in zip(a, b)) / len(valid) if valid else None}

    windows = {name: stats([r for r in rows if start <= int(r["month"][:4]) <= end])
               for name, start, end in (("all", 2005, 2025), ("2005-2017", 2005, 2017),
                                         ("2018-2021", 2018, 2021), ("2022-2025", 2022, 2025))}
    years = {str(year): stats([r for r in rows if r["month"].startswith(str(year))])
             for year in range(2005, 2026)}
    extremes = sorted((r for r in rows if r["difference_pp"] is not None),
                      key=lambda r: (-abs(r["difference_pp"]), r["month"]))[:10]
    return {"status": "COMPLETE" if all(not r["missing"] for r in rows) else "UNKNOWN",
            "monthly": rows, "windows": windows, "years": years, "largest_absolute_differences": extremes}


def main() -> None:
    verify(PROTOCOL, PROTOCOL_HASH)
    code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    raw = {name: verify(DATA / name, spec["sha256"], spec["bytes"]) for name, spec in INPUTS.items()}
    f, description = parse_french(raw["F-F_Momentum_Factor_monthly_CSV.zip"])
    table = pq.read_table(pyarrow.BufferReader(raw["PredictorLSretWide.parquet"]), columns=["date", "Mom12m"])
    signal = table["Mom12m"]
    nonfinite = pc.and_(pc.is_valid(signal), pc.invert(pc.is_finite(signal)))
    if pc.any(pc.fill_null(nonfinite, False)).as_py():
        raise ValueError("nonfinite non-null OpenSourceAP value")
    ap = parse_openap(table.to_pandas())
    result = compare(f, ap)
    verify(PROTOCOL, PROTOCOL_HASH)
    for name, spec in INPUTS.items():
        verify(DATA / name, spec["sha256"], spec["bytes"])
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != code_hash:
        raise ValueError("comparison program changed during run")
    receipt = {"protocol_sha256": PROTOCOL_HASH, "inputs": INPUTS, "french_description": description,
               "program_sha256": code_hash,
               "comparison_time_utc": datetime.now(timezone.utc).isoformat(),
               "software": {"pandas": pd.__version__, "pyarrow": pyarrow.__version__},
               "interpretation": "different public long-short publisher portfolios; not candidate or account evidence",
               **result}
    (ROOT / "MOMENTUM_PUBLISHER_COMPARISON_RECEIPT.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    def fnum(value):
        return "UNKNOWN" if value is None else f"{value:.4f}"
    lines = ["# Published monthly momentum comparison", "",
             "Different public long-short aggregates; not the candidate, a funded account, or independent OOS. "
             "Both may use overlapping CRSP data, and neither is an independent source-level replication. "
             "Vintage overlap is not identical-source proof. Costs are unknown.", "",
             "OpenSourceAP's portfolio uses equal stock weights, 10% extreme groups and a three-month "
             "signal update period. French MOM uses value-weighted portfolios, 30/70 NYSE breakpoints "
             "and monthly 2×3 size/momentum sorts. Their signals, constituents and source versions may "
             "also differ; no observed difference is attributed to any one of these features. "
             "The difference column is OpenSourceAP minus French in percentage points per month, "
             "including the 2022–2025 row.", "",
             "| Window | Paired / expected | French 12× mean % | OpenSourceAP 12× mean % | Mean difference pp/month | Pearson r | Sign agreement |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name, item in [*result["windows"].items(), *result["years"].items()]:
        lines.append(f"| {name} | {item['paired']} / {item['expected']} | {fnum(item['french_annualized_arithmetic_percent'])} | "
                     f"{fnum(item['openap_annualized_arithmetic_percent'])} | {fnum(item['mean_difference_pp'])} | "
                     f"{fnum(item['pearson_correlation'])} | {fnum(item['sign_agreement'])} |")
    lines.extend(["", "Largest absolute monthly differences (OpenSourceAP minus French):", "",
                  "| Month | French % | OpenSourceAP % | Difference pp |",
                  "|---|---:|---:|---:|"])
    for item in result["largest_absolute_differences"]:
        lines.append(f"| {item['month']} | {fnum(item['french_percent'])} | "
                     f"{fnum(item['openap_percent'])} | {fnum(item['difference_pp'])} |")
    lines.extend(["", "The annualized figures are 12 times monthly arithmetic means, not CAGR or net returns. "
                  "Pearson and sign agreement are descriptive only. The JSON receipt preserves every month and "
                  "the 10 largest absolute differences; no difference is attributed to a specific cause. "
                  "See [protocol](MOMENTUM_PUBLISHER_COMPARISON_PROTOCOL.md) for source and construction boundaries.",
                  "", "Reproduce offline using pandas and PyArrow: `PYTHONPATH=agent python "
                  "agent/research/high_quality_factors/momentum_publisher_comparison.py`. Input hashes are verified first.", ""])
    (ROOT / "MOMENTUM_PUBLISHER_COMPARISON_RESULTS.md").write_text("\n".join(lines))
    print(json.dumps({"status": result["status"], "all": result["windows"]["all"]}))


if __name__ == "__main__":
    main()
