"""Tie absent quote rows to sourced issuer events without dropping cohort members."""

import argparse
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

from preflight_forward_sources import ANCHOR, LIFECYCLE, OHLC
from run_native import HERE, PRIOR, read, save, sha


def archive_quote_candidates(gaps):
    archive = HERE.parent / "broad_price_units_20261105_v1"
    receipt = read(archive / "normalization_summary.json")
    path = Path(receipt["file"])
    if sha(path) != receipt["sha256"]:
        raise ValueError("previously audited quote archive changed")
    fields = {f"nominal_candidate_{key}": key for key in OHLC}
    table = pd.read_parquet(path)
    result = {}
    for symbol, gap in gaps.items():
        days = gap["unexplained_sessions"]
        if not days:
            continue
        subset = table.loc[table.historical_symbol.eq(symbol) & table.error.isna()].set_index("date")
        old = pd.read_csv(PRIOR / f"inputs/US/prices/{symbol}.US.csv", index_col=0)
        reference = old.loc[:str(ANCHOR.date()), OHLC].dropna().tail(10)
        prices = subset[list(fields)].rename(columns=fields).astype(float)
        if not reference.empty:
            pd.testing.assert_frame_equal(prices.reindex(reference.index), reference, atol=1e-8, rtol=0)
        available = prices.reindex(days).dropna()
        result[symbol] = {
            "archived_quote_candidates": available.to_dict(orient="index"),
            "remaining_quote_gaps": list(pd.Index(days).difference(available.index)),
            "same_admitted_anchor_rows": len(reference),
        }
    return {"file": str(path), "sha256": receipt["sha256"], "coverage": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check-archive", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    inventory = read(args.inventory)
    through = inventory["through"]
    closed = {
        event["symbol"]: event
        for event in read(LIFECYCLE)["events"]
        if event["old_common_terminates"]
        and event["kind"] != "HOLDING_COMPANY_SUCCESSION"
        and event["effective_date"] <= through
    }
    aliases = {}
    gaps = {}
    for symbol, row in inventory["evidence"].items():
        chart = row["chart"]
        if "alias_evidence" in chart:
            aliases[symbol] = {
                "quoted_symbol": chart["quote_meta"]["symbol"],
                "source": chart["alias_evidence"],
                "quote_overlap": chart["quote_overlap"],
                "total_return_overlap": chart["total_return_overlap"],
            }
        if symbol not in closed and not chart["missing_sessions"]:
            continue
        terminal = closed.get(symbol)
        if not terminal:
            gaps[symbol] = {"unexplained_sessions": chart["missing_sessions"]}
            continue
        source = terminal["source"]
        if sha(Path(source["file"])) != source["sha256"] or terminal["historical_issuer_cik"] != row["cik"]:
            raise ValueError(f"terminal event does not match archived evidence: {symbol}")
        end = terminal["effective_date"]
        gaps[symbol] = {
            "kind": terminal["kind"],
            "old_common_terminated": end,
            "unexplained_sessions": [day for day in chart["missing_sessions"] if day < end],
            "quarantine_vendor_quote": terminal["kind"] == "CLASS_B_ELECTION_MERGER",
            "source": source,
        }

    calendar = xcals.get_calendar("XNYS", start=ANCHOR, end=pd.Timestamp(through) + pd.Timedelta(days=7))
    if not calendar.is_session(through):
        raise ValueError("inventory cutoff is not a regular session")
    save(
        args.output,
        {
            "input_inventory": str(args.inventory.resolve()),
            "input_inventory_sha256": sha(args.inventory),
            "lifecycle_sha256": sha(LIFECYCLE),
            "session_cutoff": through,
            "terminal_members_retained": sum("old_common_terminated" in value for value in gaps.values()),
            "complete_active_price_candidates_including_SPY": sum(symbol not in gaps for symbol in inventory["evidence"]),
            "pre_termination_quote_gaps": sum(len(value["unexplained_sessions"]) for value in gaps.values()),
            "confirmed_same_security_aliases": aliases,
            "gap_review": gaps,
            "archive_quote_candidates": archive_quote_candidates(gaps) if args.check_archive else None,
            "admitted_for_execution": False,
        },
    )


if __name__ == "__main__":
    main()
