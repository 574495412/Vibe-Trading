"""Locate existing price candidates before further provider retries or promotion."""
from pathlib import Path
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from backtest.loaders.base import validate_ohlc
from common import HERE,QUOTE,read,save,sha


def main():
    window = read(QUOTE / "research_window_requirements.json")
    names = [s.removesuffix(".US") for s in window["initial_source_window_unavailable"]]
    folder = HERE.parent / "broad_price_units_20261105_v1"
    checkpoint = read(folder / "checkpoint.json")
    file = folder / "nominal_price_candidates.parquet"
    assert sha(file) == checkpoint["files"][str(file)]["sha256"]
    source = pd.read_parquet(file)
    source["date"] = pd.to_datetime(source.date)
    expected = xcals.get_calendar("XNYS").sessions_in_range("2020-01-02","2022-12-31")
    rows = []
    for symbol in names:
        selection = source.loc[source.historical_symbol.eq(symbol)].set_index("date").sort_index()
        if selection.empty:
            rows.append(dict(symbol=symbol,status="absent_from_this_frozen_archive",not_replaced=True))
            continue
        frame = selection[["nominal_candidate_"+k for k in ("open","high","low","close")]].astype(float)
        frame.columns = ["open","high","low","close"]
        frame = frame.loc["2020-01-02":"2022-12-31"]
        clean = validate_ohlc(frame,strategy="drop")
        rows.append(dict(symbol=symbol,status="frozen_candidate_available",rows=len(frame),first=str(frame.index[0].date()),last=str(frame.index[-1].date()),
            complete_structural_required_window=clean.index.equals(expected),
            invalid_ohlc_dates=[str(d.date()) for d in frame.index.difference(clean.index)],
            package_labels=selection.package_label.unique().tolist(),
            source_kind_assumptions_need_original_review=True,
            issuer_class_predecessor_and_action_contracts_not_inferred=True,
            potential_regular_vs_when_issued_session_review=symbol in {"CARR","OTIS"},
            positive_price_availability_is_not_tradability=True,primary_cohort_source_replaced=False))
    save(HERE / "frozen_window_candidates.json",dict(requested_initial_gap_symbols=15,source_path=str(file),source_sha256=sha(file),
        source_original_checkpoint_sha256=sha(folder/"checkpoint.json"),rows=rows,
        available_frozen_candidates=sum(r["status"]=="frozen_candidate_available" for r in rows),
        reason_for_audit="Source availability differs from legal identity, regular-session start and return/action readiness; inspect existing sources before repeated live requests",
        no_forward_fill_no_source_replacement=True,no_factor_or_account_returns_computed=True,full_strategy_admission=False))
    print("FROZEN_WINDOW_CANDIDATES",sum(r["status"]=="frozen_candidate_available" for r in rows),"of15",flush=True)


if __name__ == "__main__": main()
