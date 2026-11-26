"""Inspect native OHLC validation, market sessions and unresolved source gaps."""
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from backtest.loaders.base import validate_ohlc
from prepare_universe import HERE, read, save, sha


def main():
    calendar = xcals.get_calendar("XNYS").sessions_in_range("2019-01-01", "2022-12-31")
    findings, successful = [], set()
    for owner, filename in (("yahoo", "price_acquisition.json"), ("longbridge", "longbridge_acquisition.json")):
        intake = read(HERE / filename)
        for row in read(intake["receipts"]):
            if row["status"] != "candidate_history_captured":
                continue
            assert sha(row["path"]) == row["sha256"]
            frame = pd.read_csv(row["path"], index_col=0, parse_dates=True, float_precision="round_trip")
            assert frame.index.is_unique and frame.index.is_monotonic_increasing
            assert frame.index.isin(calendar).all()
            assert np.isfinite(frame[["open", "high", "low", "close", "volume"]]).all().all()
            assert frame.volume.ge(0).all()
            clean = validate_ohlc(frame.copy(), strategy="drop")
            missing = calendar.difference(frame.index)
            inside = missing[(missing >= frame.index[0]) & (missing <= frame.index[-1])]
            detail = dict(symbol=row["symbol"], provider=owner, control=row["control"],
                source_sha256=row["sha256"], native_ohlc_invalid_dates=[str(d.date()) for d in frame.index.difference(clean.index)],
                off_calendar_dates=[], duplicate_dates=[], observed_rows=len(frame),
                first=str(frame.index[0].date()), last=str(frame.index[-1].date()),
                missing_inside_observed_span=[str(d.date()) for d in inside],
                absent_before=int((missing < frame.index[0]).sum()), absent_after=int((missing > frame.index[-1]).sum()),
                zero_volume_dates=[str(d.date()) for d in frame.index[frame.volume.eq(0)]],
                original_provider_rows_preserved=True, identity_and_actions_admitted=False)
            if owner == "yahoo":
                assert sha(row["raw_path"]) == row["raw_sha256"]
                original = read(row["raw_path"])["chart"]["result"][0]
                quote = original["indicators"]["quote"][0]
                flags = [i for i in range(len(original.get("timestamp", [])))
                         if all(i < len(quote.get(c,[])) and quote[c][i] is not None for c in ("open","high","low","close"))]
                volume = quote.get("volume", [])
                detail["raw_null_volume_on_complete_ohlc"] = sum(i >= len(volume) or volume[i] is None for i in flags)
            findings.append(detail)
            if not row["control"]:
                successful.add(row["symbol"])
    expected = {r["symbol"] for r in read(HERE / "coverage.json")["missing_exact_existing_price_labels"]}
    assert successful.issubset(expected) and len(successful) == 25
    save("source_validation.json", dict(native_validator="backtest.loaders.base.validate_ohlc(strategy='drop') on a detached copy",
        newly_captured_symbols=sorted(successful), still_without_exact_label_history=sorted(expected-successful),
        validations=findings, total_new_candidate_symbols=25, remaining_old_label_gaps=len(expected-successful),
        financial_inputs_admitted=0, native_strategy_accounts_run=0,
        note="Absent tails may reflect listing, termination or aliases; no identity/action inference is made from coverage alone."))
    print("SOURCE_VALIDATED",len(findings),"provider/control frames; new candidates",len(successful),
          "remaining",len(expected-successful),flush=True)


if __name__ == "__main__":
    main()
