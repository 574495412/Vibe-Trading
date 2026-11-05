"""Retrospective AXP/AMP source-price semantics check; not a backtest.

The three issuer-document values are manually transcribed source assertions,
not PDF text extracted by this script.  Hashes bind the inspected bytes; they
do not authenticate the issuer document, historical availability or fills.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parent
PRICES = ROOT / "data/sp500_20261031/prices.parquet"
PDF = ROOT / "data/axp_amp_price_audit/canadian_20060303.pdf"
EXPECTED = {
    "prices": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
    "issuer_pdf": "9b42255324bc8fc0c2063cb609c6502e77c5ace5e2a826837fd59fa1ab126065",
}
ISSUER = {"cum_axp_close_usd": 57.44, "ex_axp_close_usd": 50.28,
          "amp_when_issued_close_usd": 35.80, "amp_shares_per_axp": 0.2}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def check_inputs() -> None:
    if {"prices": sha(PRICES), "issuer_pdf": sha(PDF)} != EXPECTED:
        raise ValueError("input file hash mismatch")


def run() -> dict:
    check_inputs()
    source = ds.dataset(PRICES, format="parquet")
    condition = ((ds.field("ticker").isin(["AXP", "AMP"]))
                 & (ds.field("date") >= pd.Timestamp("2005-09-30").to_pydatetime())
                 & (ds.field("date") <= pd.Timestamp("2005-10-03").to_pydatetime()))
    rows = source.to_table(columns=["date", "ticker", "close", "stock_splits", "source"],
                           filter=condition).to_pylist()
    by_key = {}
    for row in rows:
        key = (row["ticker"], row["date"].date().isoformat())
        if key in by_key:
            raise ValueError(f"duplicate source row: {key}")
        by_key[key] = row
    required = (("AXP", "2005-09-30"), ("AMP", "2005-09-30"), ("AXP", "2005-10-03"))
    if not all(k in by_key for k in required):
        raise ValueError("required source row missing")
    selected = {f"{ticker}_{date}": by_key[(ticker, date)] for ticker, date in required}
    for row in selected.values():
        row["date"] = row["date"].date().isoformat()
        if row["source"] != "yahoo" or not math.isfinite(float(row["close"])) or row["close"] <= 0:
            raise ValueError("unexpected source or invalid close")
    axp = float(selected["AXP_2005-09-30"]["close"])
    amp = float(selected["AMP_2005-09-30"]["close"])
    adjustment = float(selected["AXP_2005-10-03"]["stock_splits"])
    if not math.isfinite(adjustment) or adjustment <= 0:
        raise ValueError("invalid observed source multiplier")
    ratio = ISSUER["amp_shares_per_axp"]
    official_sum = ISSUER["ex_axp_close_usd"] + ratio * ISSUER["amp_when_issued_close_usd"]
    naive_double = ISSUER["cum_axp_close_usd"] + ratio * ISSUER["amp_when_issued_close_usd"]
    results = {
        "issuer_decomposed_usd_per_parent": official_sum,
        "issuer_decomposition_minus_cum_usd": official_sum - ISSUER["cum_axp_close_usd"],
        "source_ex_axp_plus_amp_usd_per_parent": axp + ratio * amp,
        "source_decomposition_minus_issuer_cum_usd": axp + ratio * amp - ISSUER["cum_axp_close_usd"],
        "source_axp_times_later_field_usd": axp * adjustment,
        "source_reconstruction_minus_issuer_cum_usd": axp * adjustment - ISSUER["cum_axp_close_usd"],
        "hypothetical_cum_plus_child_usd": naive_double,
        "hypothetical_double_count_fraction": (naive_double - ISSUER["cum_axp_close_usd"]) / ISSUER["cum_axp_close_usd"],
    }
    check_inputs()
    return {"status": "RETROSPECTIVE_CASE_NOT_ADMITTED",
            "code_sha256": sha(Path(__file__).resolve()),
            "input_sha256": EXPECTED,
            "issuer_pdf_url": "https://media.corporate-ir.net/media_files/irol/64/64467/canadianshareholders.pdf",
            "issuer_pdf_document_date": "2006-03-03",
            "issuer_values_manually_transcribed_not_extracted": ISSUER,
            "source_rows": selected, "arithmetic": results,
            "limitations": ["Selected after examining the sources; not a preregistered test.",
                "One source label match is not permanent-security identity or tradability.",
                "An issuer's 2006 valuation illustration is not a 2005 publication or actual broker fill.",
                "The stock_splits number is a price-adjustment clue, not the share distribution ratio.",
                "No account result or factor performance is calculated."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run()
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"status": result["status"], "arithmetic": result["arithmetic"]}, indent=2))


if __name__ == "__main__":
    main()
