"""Offline arithmetic calibration of pinned French daily MOM; standard library only."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data/high_quality_factors"
OUT = Path(__file__).resolve().parent
PROTOCOL = OUT / "FRENCH_REFERENCE_PROTOCOL.md"
PROTOCOL_SHA256 = "150df0a20818c2b6fbc755b62bc88874e46a1f6f4f39c8c58fe3d71465a8a0ad"
SOURCES = {
    "mom": {
        "file": "F-F_Momentum_Factor_daily_CSV.zip",
        "member": "F-F_Momentum_Factor_daily.csv",
        "sha256": "e56d5bc845544e2993e77353b12c611cfce3149ef754f9b59fc67904ddadd369",
        "url": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_daily_CSV.zip",
        "header": ["", "Mom"],
    },
    "calendar": {
        "file": "F-F_Research_Data_Factors_daily_CSV.zip",
        "member": "F-F_Research_Data_Factors_daily.csv",
        "sha256": "96c23b88e651cbfff3740a53f8225e59ee39893371e96385a1d8125ec2cd9c89",
        "url": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip",
        "header": ["", "Mkt-RF", "SMB", "HML", "RF"],
    },
}
WINDOWS = [("train_calendar", 2005, 2017), ("validation_calendar", 2018, 2021), ("project_oos_calendar", 2022, 2025)]
MISSING = {Decimal("-99.99"), Decimal("-999")}


def parse(source: dict, data_dir: Path):
    raw = (data_dir / source["file"]).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != source["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {source['file']}: {actual}")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.namelist() != [source["member"]]:
            raise ValueError(f"unexpected ZIP members: {archive.namelist()}")
        content = archive.read(source["member"]).decode("utf-8-sig")
    lines = content.splitlines()
    header = None
    for i, line in enumerate(lines):
        row = [x.strip() for x in next(csv.reader([line]))]
        if row == source["header"]:
            header = i
            break
    if header is None:
        raise ValueError(f"missing expected header {source['header']}")
    text_header = "\n".join(lines[:header]).strip()
    match = re.search(r"using the (\d{6}) CRSP database", text_header)
    if not match:
        raise ValueError("missing publisher vintage declaration")
    records = {}
    previous = None
    finished = False
    for line in lines[header + 1:]:
        if not line.strip():
            if records:
                finished = True
            continue
        row = next(csv.reader([line]))
        key = row[0].strip()
        if not re.fullmatch(r"\d{8}", key):
            if finished and key.startswith("Copyright "):
                continue
            raise ValueError(f"unexpected row: {line!r}")
        if finished:
            raise ValueError("dated row after table terminator")
        if len(row) != len(source["header"]):
            raise ValueError(f"wrong column count: {line!r}")
        day = date(int(key[:4]), int(key[4:6]), int(key[6:8]))
        if previous is not None and day <= previous:
            raise ValueError(f"duplicate or out-of-order date: {key}")
        previous = day
        token = row[1].strip()
        if not token:
            records[day] = (None, token)
            continue
        try:
            value = Decimal(token)
        except InvalidOperation as exc:
            raise ValueError(f"invalid value {token!r} on {day}") from exc
        if not value.is_finite():
            raise ValueError(f"nonfinite value on {day}")
        records[day] = (None if value in MISSING else value, token)
    if not records:
        raise ValueError("empty table")
    return records, {"url": source["url"], "file": source["file"], "member": source["member"],
                     "sha256": actual, "bytes": len(raw), "publisher_crsp_vintage": match.group(1),
                     "publisher_description": text_header, "first_date": str(min(records)),
                     "last_date": str(max(records)), "rows": len(records)}


def period(name, start, end, mom, calendar):
    md = {d for d in mom if start <= d.year <= end}
    cd = {d for d in calendar if start <= d.year <= end}
    values = [mom[d][0] for d in sorted(md) if mom[d][0] is not None]
    missing = [{"date": str(d), "raw_token": mom[d][1]} for d in sorted(md) if mom[d][0] is None]
    if not values or not cd:
        raise ValueError(f"missing observations or calendar in {name}")
    total = sum(values, Decimal(0))
    avg = total / len(values)
    return {"period": name, "start": f"{start}-01-01", "end": f"{end}-12-31",
            "mom_rows": len(md), "valid_observations": len(values), "calendar_rows": len(cd),
            "missing_values": missing, "only_mom_dates": [str(d) for d in sorted(md-cd)],
            "only_calendar_dates": [str(d) for d in sorted(cd-md)],
            "complete_against_reference": not (missing or md != cd),
            "sum_daily_percent_exact": str(total), "mean_daily_percent": str(avg),
            "annualized_arithmetic_mean_percent": str(avg * 252)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--protocol-file", type=Path, default=PROTOCOL)
    args = parser.parse_args()
    actual_protocol_hash = hashlib.sha256(args.protocol_file.read_bytes()).hexdigest()
    if actual_protocol_hash != PROTOCOL_SHA256:
        raise ValueError(f"protocol SHA-256 mismatch for {args.protocol_file}: {actual_protocol_hash}")
    mom, meta_mom = parse(SOURCES["mom"], args.data_dir)
    calendar, meta_calendar = parse(SOURCES["calendar"], args.data_dir)
    if meta_mom["publisher_crsp_vintage"] != meta_calendar["publisher_crsp_vintage"]:
        raise ValueError("source vintages differ")
    periods = [period(name, start, end, mom, calendar) for name, start, end in WINDOWS]
    years = [period(str(y), y, y, mom, calendar) for y in range(2005, 2026)]
    receipt = {"protocol_sha256": actual_protocol_hash,
               "retrieved_at_utc": "2026-11-02T16:13:15Z", "source_basis": "current US research returns; CIZ era",
               "formula": "252 * sum(daily_MOM_percent) / valid_observations",
               "units": "daily percent; annualized arithmetic mean percent per year; not CAGR",
               "missing_tokens": ["-99.99", "-999"], "duplicates_and_order": "rejected before calculation",
               "sources": {"mom": meta_mom, "calendar": meta_calendar}, "periods": periods, "years": years,
               "limitations": ["public long-short aggregate; not stock-level candidate or account return",
                 "project OOS dates are not an independent academic out-of-sample test",
                 "calendar comparison cannot detect a date missing from both sources",
                 "no proof of constituents, executable fills, costs or delisting cash flows"]}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "french_reference_receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    lines = ["# French daily MOM: arithmetic reference receipt", "",
             "Reference aggregate, not strategy or account performance. Source CRSP vintage: 202609 (CIZ-era release).",
             "The OOS label denotes the project calendar only, not academic independence. Values are in percent per year,",
             "calculated as 252 times the unweighted mean daily percent; they are not CAGR or compounded returns.", "",
             "| Period | Observations | Missing values | Calendar-only dates | MOM-only dates | Annualized mean % |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in periods + years:
        lines.append(f"| {row['period']} | {row['valid_observations']} | {len(row['missing_values'])} | {len(row['only_calendar_dates'])} | {len(row['only_mom_dates'])} | {Decimal(row['annualized_arithmetic_mean_percent']):.4f} |")
    lines += ["", "Input hashes, exact sums, source descriptions, date-level exceptions and limitations are in",
              "`french_reference_receipt.json`. Dates absent from both files cannot be detected by the calendar check.", ""]
    (args.output_dir / "FRENCH_REFERENCE_RESULTS.md").write_text("\n".join(lines))
    print(json.dumps({"periods": periods, "output_dir": str(args.output_dir)}, indent=2))


if __name__ == "__main__":
    main()
