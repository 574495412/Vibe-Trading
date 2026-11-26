"""Use existing quote-only credentials to supplement unavailable historical labels."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os

from dotenv import dotenv_values
from prepare_universe import HERE, read, save, sha

ROOT = HERE.parents[2]
for name, value in dotenv_values(ROOT / ".env.longbridge-paper", interpolate=False).items():
    if name in {"LONGBRIDGE_APP_KEY", "LONGBRIDGE_APP_SECRET", "LONGBRIDGE_ACCESS_TOKEN"} and value:
        os.environ[name] = value
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from backtest.loaders.longbridge import LongbridgeLoader


def main():
    prior = read(HERE / "price_acquisition.json")
    unavailable = [r["symbol"] for r in read(Path(prior["receipts"]))
                   if not r["control"] and r["status"] != "candidate_history_captured"]
    symbols = ["AAPL", *unavailable]
    out = HERE / "runtime/longbridge_v1"
    out.mkdir(exist_ok=False)
    plan = dict(frozen_at=datetime.now(timezone.utc).isoformat(), source="Native LongbridgeLoader NoAdjust",
        symbols=symbols, start="2019-01-01", end="2022-12-31", interval="1D", quote_only=True,
        trade_context_created=False, credentials_copied_or_modified=False,
        native_loader_sha256=sha(ROOT / "agent/backtest/loaders/longbridge.py"),
        prior_yahoo_adjusted_data_will_not_be_mixed=True, identity_and_actions_admitted=False)
    (out / "plan.json").write_text(json.dumps(plan,indent=2) + "\n")
    loader, receipts = LongbridgeLoader(), []
    for symbol in symbols:
        row = dict(symbol=symbol, control=symbol=="AAPL")
        try:
            frames = loader.fetch([symbol + ".US"], plan["start"], plan["end"], interval="1D")
            frame = frames.get(symbol + ".US")
            if frame is None or frame.empty:
                row.update(status="empty_or_unavailable_history")
            else:
                path = out / (symbol + ".csv")
                frame.to_csv(path,index_label="date")
                row.update(status="candidate_history_captured", path=str(path),sha256=sha(path),rows=len(frame),
                    first=str(frame.index[0].date()), last=str(frame.index[-1].date()),
                    positive_volume_rows=int(frame.volume.gt(0).sum()), admitted_for_backtest=False)
        except Exception as error:
            row.update(status="provider_request_or_contract_failure",error_type=type(error).__name__)
        receipts.append(row)
        (out / "receipts.json").write_text(json.dumps(receipts,ensure_ascii=False,indent=2) + "\n")
        print("LONG_QUOTE",len(receipts),len(symbols),symbol,row["status"],flush=True)
        if row["control"] and row["status"] != "candidate_history_captured":
            break
    save("longbridge_acquisition.json",dict(plan=str(out/"plan.json"),receipts=str(out/"receipts.json"),
        planned=len(symbols),attempted=len(receipts),unattempted=symbols[len(receipts):],
        candidate_old_symbols=[r["symbol"] for r in receipts if not r["control"] and r["status"]=="candidate_history_captured"],
        backtest_inputs_admitted=0))


if __name__ == "__main__":
    main()
