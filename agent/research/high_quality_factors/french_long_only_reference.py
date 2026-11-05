"""Frozen published long-only reference, not the project's account backtest."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import platform
import re
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data/french_long_only_reference/10_Portfolios_Prior_12_2_CSV.zip"
EXPECTED_SHA256 = "688467caa28578a8dca70698537c4f03c406b246350b6f3e9c396e15e1e7964f"
URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/10_Portfolios_Prior_12_2_CSV.zip"
SECTIONS = ("Average Equal Weighted Returns -- Monthly", "Average Value Weighted Returns -- Annual")
COLUMNS = ["Lo PRIOR", *(f"PRIOR {i}" for i in range(2, 10)), "Hi PRIOR"]
MISSING = {Decimal("-99.99"), Decimal("-999")}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(data: bytes) -> dict[str, list[Decimal | None]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.namelist() != ["10_Portfolios_Prior_12_2.csv"]:
            raise ValueError("unexpected archive contents")
        lines = archive.read(archive.namelist()[0]).decode("latin-1").splitlines()
    marks = []
    for section in SECTIONS:
        matched = [i for i, line in enumerate(lines) if line.strip() == section]
        if len(matched) != 1:
            raise ValueError(f"missing or duplicated section: {section}")
        marks.append(matched[0])
    if marks[1] <= marks[0]:
        raise ValueError("section order")
    header = next(csv.reader([lines[marks[0] + 1]]))
    if [x.strip() for x in header] != [""] + COLUMNS:
        raise ValueError("unexpected momentum decile header")
    records = {}
    previous = ""
    for row in csv.reader(lines[marks[0] + 2:marks[1]]):
        if not row or all(not v.strip() for v in row):
            continue
        if len(row) != 11:
            raise ValueError("malformed monthly row")
        date = row[0].strip()
        if not re.fullmatch(r"\d{6}", date) or not 1 <= int(date[4:]) <= 12 or date <= previous:
            raise ValueError("bad or unsorted monthly date")
        previous = date
        vals = []
        for value in row[1:]:
            try:
                number = Decimal(value.strip())
            except InvalidOperation as exc:
                raise ValueError("invalid return") from exc
            if not number.is_finite():
                raise ValueError("nonfinite return")
            vals.append(None if number in MISSING else number)
        records[date] = vals
    return records


def calculate(records: dict[str, list[Decimal | None]]) -> dict:
    months = []
    for year in range(2005, 2026):
        for month in range(1, 13):
            key = f"{year:04}{month:02}"
            raw = records.get(key)
            if raw is not None and len(raw) != 10:
                raise ValueError("ten returns required")
            missing = COLUMNS if raw is None else [COLUMNS[i] for i, x in enumerate(raw) if x is None]
            # All statistics use the identical complete ten-decile sample.
            winner = raw[9] if raw is not None and not missing else None
            benchmark = sum(raw, Decimal(0)) / 10 if raw is not None and not missing else None
            spread = winner - benchmark if winner is not None else None
            months.append({"month": key[:4] + "-" + key[4:],
                           "source_deciles_percent": None if raw is None else
                           {name: float(value) if value is not None else None for name, value in zip(COLUMNS, raw)},
                           "missing_deciles": list(missing),
                           "winner_percent": float(winner) if winner is not None else None,
                           "decile_average_percent": float(benchmark) if benchmark is not None else None,
                           "winner_minus_decile_average_pp": float(spread) if spread is not None else None})

    def summarize(subset):
        paired = [r for r in subset if r["winner_percent"] is not None]
        n = len(paired)
        # Inputs are two-decimal percent; Decimal(str(...)) avoids binary drift.
        def mean(key):
            return sum((Decimal(str(r[key])) for r in paired), Decimal(0)) / n if n else None
        win, base, spread = (mean(k) for k in ("winner_percent", "decile_average_percent", "winner_minus_decile_average_pp"))
        return {"expected_months": len(subset), "paired_months": n,
                "missing_months": [r["month"] for r in subset if r["winner_percent"] is None],
                "winner_arithmetic_annual_percent": float(win * 12) if n else None,
                "comparator_arithmetic_annual_percent": float(base * 12) if n else None,
                "difference_mean_pp_month": float(spread) if n else None,
                "difference_arithmetic_annual_pp": float(spread * 12) if n else None,
                "winner_strictly_higher_fraction": sum(r["winner_minus_decile_average_pp"] > 0 for r in paired) / n if n else None}

    years = {str(y): summarize([r for r in months if r["month"].startswith(str(y))]) for y in range(2005, 2026)}
    periods = {label: summarize([r for r in months if low <= int(r["month"][:4]) <= high])
               for label, low, high in (("2005-2017", 2005, 2017), ("2018-2021", 2018, 2021),
                                        ("2022-2025", 2022, 2025))}
    return {"years": years, "periods": periods, "months": months}


def main() -> None:
    raw = DATA.read_bytes()
    if digest(raw) != EXPECTED_SHA256:
        raise ValueError("source ZIP hash mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        header = archive.read("10_Portfolios_Prior_12_2.csv").decode("latin-1").splitlines()[:7]
    if "202609 CRSP database" not in header[0]:
        raise ValueError("unexpected source vintage")
    result = calculate(parse(raw))
    if digest(DATA.read_bytes()) != EXPECTED_SHA256:
        raise ValueError("source ZIP changed during run")
    receipt = {"status": "PUBLISHED_AGGREGATE_REFERENCE_ONLY",
               "source_url": URL, "downloaded_at_utc": "2026-11-02T17:19:45Z",
               "source_bytes": len(raw), "source_sha256": EXPECTED_SHA256,
               "source_description": header, "script_sha256": digest(Path(__file__).read_bytes()),
               "protocol_sha256": digest((ROOT / "FRENCH_LONG_ONLY_REFERENCE_PROTOCOL.md").read_bytes()),
               "runtime": {"python": platform.python_version()},
               "benchmark": "simple average of ten equal-weighted decile returns; not an equal-stock-weighted market",
               **result}
    (ROOT / "FRENCH_LONG_ONLY_REFERENCE_RECEIPT.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    lines = ["# French published long-only momentum reference", "",
             "Published aggregate, not the frozen candidate or a funded account. "
             "The comparator equally weights decile portfolios, not stocks; transaction costs are unknown.", "",
             "| Window | Complete months | Winner 12× mean % | Comparator 12× mean % | Difference pp/month | Winner higher % |",
             "|---|---:|---:|---:|---:|---:|"]
    for name, item in list(result["periods"].items()) + list(result["years"].items()):
        def fmt(x):
            return "UNKNOWN" if x is None else f"{x:.4f}"
        fraction = item["winner_strictly_higher_fraction"]
        lines.append(f"| {name} | {item['paired_months']}/{item['expected_months']} | "
                     f"{fmt(item['winner_arithmetic_annual_percent'])} | {fmt(item['comparator_arithmetic_annual_percent'])} | "
                     f"{fmt(item['difference_mean_pp_month'])} | {fmt(fraction * 100 if fraction is not None else None)} |")
    lines.extend(["", "Annualized arithmetic means are twelve times observed monthly averages, not CAGR or net returns. "
                  "Incomplete months and all underlying values are in the JSON receipt. "
                  "The 2022–2025 period is not independent out-of-sample evidence for these published portfolios.", "",
                  "Reproduce offline: `python agent/research/high_quality_factors/french_long_only_reference.py`. "
                  "See the [frozen protocol](FRENCH_LONG_ONLY_REFERENCE_PROTOCOL.md) for construction differences and evidence limits."])
    (ROOT / "FRENCH_LONG_ONLY_REFERENCE_RESULTS.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"months": len(result["months"]),
                      "complete_months": sum(x["winner_percent"] is not None for x in result["months"]),
                      "status": receipt["status"]}))


if __name__ == "__main__":
    main()
