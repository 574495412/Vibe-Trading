"""Archive raw chart responses and native normalization for missing old labels."""
from datetime import datetime, timezone
from pathlib import Path
import os

os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from backtest.loaders._http import throttled_get_json
from backtest.loaders import yahoo_client
from backtest.loaders.yahoo_loader import _epoch_seconds, _rows_to_frame
from prepare_universe import HERE, read, save, sha


def main():
    coverage = read(HERE / "coverage.json")
    symbols = ["AAPL", *[r["symbol"] for r in coverage["missing_exact_existing_price_labels"]]]
    stage = HERE / "runtime/prices_v1"
    stage.mkdir(exist_ok=False)
    plan = dict(frozen_at=datetime.now(timezone.utc).isoformat(), source="Native throttled Yahoo chart client and normalization",
        coverage_sha256=sha(HERE / "coverage.json"), symbols=symbols, control="AAPL", interval="1d",
        start="2019-01-01", end="2022-12-31", fixed_old_labels_only=True,
        price_basis="Native Yahoo output is dividend and split adjusted. Raw provider quote/adjclose/events are archived separately.",
        not_as_traded_execution_quotes=True, identity_and_actions_admitted=False,
        native_owner_sha256={str(p):sha(p) for p in (Path(yahoo_client.__file__),
            HERE.parents[2] / "agent/backtest/loaders/yahoo_loader.py", Path(__file__))})
    (stage / "plan.json").write_text(__import__("json").dumps(plan, indent=2) + "\n")
    receipts = []
    for symbol in symbols:
        code = symbol + ".US"
        row = dict(symbol=symbol, provider_symbol=yahoo_client.map_symbol(code), control=symbol=="AAPL")
        try:
            payload = throttled_get_json(
                "https://query1.finance.yahoo.com/v8/finance/chart/" + yahoo_client.map_symbol(code),
                host_key=yahoo_client.HOST_KEY, min_interval=.6,
                params=dict(interval="1d", events="div,splits", period1=_epoch_seconds(plan["start"]),
                            period2=_epoch_seconds(plan["end"])+86400))
            raw = stage / (symbol + ".json")
            raw.write_text(__import__("json").dumps(payload, ensure_ascii=False, allow_nan=False) + "\n")
            row.update(raw_path=str(raw), raw_sha256=sha(raw))
            values, currency = yahoo_client._parse_chart(payload, yahoo_client.map_symbol(code))
            frame = _rows_to_frame(values, plan["start"], plan["end"])
            if frame.empty:
                row.update(status="empty_provider_history")
            else:
                out = stage / (symbol + ".csv")
                frame.to_csv(out, index_label="date")
                meta = payload["chart"]["result"][0].get("meta", {})
                row.update(status="candidate_history_captured", path=str(out), sha256=sha(out),
                    currency=currency, provider_long_name=meta.get("longName"), provider_short_name=meta.get("shortName"),
                    provider_exchange=meta.get("exchangeName"), rows=len(frame),
                    first=str(frame.index[0].date()), last=str(frame.index[-1].date()),
                    positive_volume_rows=int(frame.volume.gt(0).sum()),
                    admitted_for_backtest=False)
        except Exception as error:
            response = getattr(error, "response", None)
            row.update(status="provider_request_or_contract_failure", error_type=type(error).__name__,
                       http_status=response.status_code if response is not None else None)
        receipts.append(row)
        (stage / "receipts.json").write_text(__import__("json").dumps(receipts,ensure_ascii=False,indent=2) + "\n")
        print("PRICE_INTAKE", len(receipts), len(symbols), symbol, row["status"], flush=True)
        if row["control"] and row["status"] != "candidate_history_captured":
            break
    save("price_acquisition.json", dict(plan=str(stage / "plan.json"),
        receipts=str(stage / "receipts.json"), planned=len(symbols), attempted=len(receipts),
        candidate_old_symbols=[r["symbol"] for r in receipts if not r["control"] and r["status"]=="candidate_history_captured"],
        unattempted=symbols[len(receipts):], backtest_inputs_admitted=0))


if __name__ == "__main__":
    main()
