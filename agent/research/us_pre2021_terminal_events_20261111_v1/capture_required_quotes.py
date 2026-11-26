"""Supplement the exact warmup requirement without changing research dates."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from datetime import datetime, timezone
import sys
from pathlib import Path

import pandas as pd

from common import HERE, QUOTE, read, save, sha


def main():
    old = HERE.parent / "us_pre2021_security_continuity_20261111_v1"
    sys.path.insert(0, str(old))
    from capture_quotes import LongbridgeLoader
    required = read(QUOTE / "research_window_requirements.json")
    symbols = [r.removesuffix(".US") for r in required["initial_source_window_unavailable"]]
    cached = {r["symbol"]:r for r in read(old / "runtime/window_gap_quotes_v1/receipts.json") if r["status"] == "captured"}
    out = HERE / "runtime/required_quote_windows_v1"
    out.mkdir(exist_ok=False)
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(), symbols=symbols,
        start=required["initial_required_first_session"], end="2022-12-31",
        original_strategy_start="2021-01-04", original_strategy_end="2022-12-30",
        required_quote_window_owner="core_momentum_252_21 min_warmup_bars=253 and frozen native preparation",
        quotes_required_manifest_sha256=sha(QUOTE / "research_window_requirements.json"),
        reuse_exact_existing_full_source_objects=True, fresh_requests_only_if_prior_attempt_failed=True,
        source="Native LongbridgeLoader NoAdjust, quote only", complete_cohort_not_changed=True,
        historical_issuer_actions_not_inferred=True, full_strategy_admission=False))
    rows, loader = [], LongbridgeLoader()
    for symbol in symbols:
        row = dict(symbol=symbol)
        try:
            if symbol in cached:
                source = cached[symbol]
                assert sha(source["path"]) == source["sha256"]
                frame = pd.read_csv(source["path"], index_col=0, parse_dates=True, float_precision="round_trip")
                row.update(reused_source_path=source["path"], reused_source_sha256=source["sha256"], fresh_network_request=False)
                frame = frame.loc[required["initial_required_first_session"]:"2022-12-31"]
            else:
                row["fresh_network_request"] = True
                frame = loader.fetch([symbol + ".US"], required["initial_required_first_session"], "2022-12-31", interval="1D").get(symbol + ".US")
            if frame is None or frame.empty:
                raise ValueError("No requested-window provider observations")
            file = out / (symbol + ".csv")
            frame.to_csv(file, index_label="date")
            row.update(status="captured", path=str(file), sha256=sha(file), rows=len(frame),
                first=str(frame.index[0].date()), last=str(frame.index[-1].date()))
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        rows.append(row)
        save(out / "receipts.json", rows)
        print("REQUIRED_QUOTE_WINDOW", symbol, row["status"], row.get("rows"), flush=True)
    save(HERE / "required_quote_capture.json", dict(expected=len(symbols), attempted=len(rows),
        captured=sum(r["status"] == "captured" for r in rows),
        fresh_request_symbols=[r["symbol"] for r in rows if r.get("fresh_network_request")],
        receipts=str(out / "receipts.json"), original_full_505_membership_unchanged=True, new_accounts_run=0))


if __name__ == "__main__": main()
