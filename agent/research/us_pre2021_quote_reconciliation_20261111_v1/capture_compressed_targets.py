"""Capture optional-backend source bytes and run the owning native loader."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from datetime import datetime, timezone
import argparse
from types import SimpleNamespace
from unittest.mock import patch

from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get
from backtest.loaders.sina_compressed import compressed_to_frame, DECODER_SHA256
from common import HERE, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=("compressed_targets_v1", "compressed_targets_v2"))
    stage = parser.parse_args().stage
    out = HERE / "runtime" / stage
    out.mkdir(exist_ok=False)
    # Fixed quote exceptions plus old/new same-share data and an interior gap.
    symbols = ["AAPL", "VIAC", "CAT", "COO", "CVS", "ROP", "CBS", "PARA", "CBOE"]
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(), symbols=symbols,
        window=["2019-01-01", "2022-12-31"], decoder_sha256=DECODER_SHA256,
        backend="Sina DataLoader(history_backend='compressed_raw')", adjustment="raw",
        same_provider_not_independent_validation=True, full_strategy_admission=False))
    cached = {r["symbol"]:r for r in read(HERE / "runtime/compressed_probe_v1/receipts.json") if r["status"] == "captured"}
    if stage == "compressed_targets_v2":
        for row in read(HERE / "runtime/compressed_targets_v1/receipts.json"):
            if row.get("raw_path"):
                cached[row["symbol"]] = dict(path=row["raw_path"], sha256=row["raw_sha256"])
    rows = []
    loader = sina_loader.DataLoader(history_backend="compressed_raw")
    for symbol in symbols:
        row = dict(symbol=symbol)
        try:
            if symbol in cached:
                source = cached[symbol]
                assert sha(source["path"]) == source["sha256"]
                raw = open(source["path"]).read()
                row.update(raw_path=source["path"], raw_sha256=source["sha256"], reused_exact_source=True)
            else:
                response = throttled_get("https://finance.sina.com.cn/staticdata/us/" + symbol,
                    host_key="sina", min_interval=.5, headers={"Referer":"https://stock.finance.sina.com.cn/"})
                file = out / (symbol + ".js")
                file.write_bytes(response.content)
                row.update(raw_path=str(file), raw_sha256=sha(file), http_status=response.status_code, reused_exact_source=False)
                response.raise_for_status()
                raw = response.text
            # Source acquisition already happened above. Replay exactly those
            # bytes at the HTTP seam, so fetch exercises the real native cache,
            # parser and canonical OHLC boundary without a second network read.
            raw_frame = compressed_to_frame(raw, "2019-01-01", "2022-12-31")
            if raw_frame is None or raw_frame.empty:
                row.update(status="no_requested_window_history")
            else:
                raw_file = out / (symbol + "_source.csv")
                raw_frame.to_csv(raw_file, index_label="date")
                response = SimpleNamespace(text=raw, raise_for_status=lambda: None)
                with patch.object(sina_loader, "throttled_get", return_value=response):
                    frame = loader.fetch([symbol + ".US"], "2019-01-01", "2022-12-31")[symbol + ".US"]
                file = out / (symbol + ".csv")
                frame.to_csv(file, index_label="date")
                row.update(status="captured", source_path=str(raw_file), source_sha256=sha(raw_file),
                    source_rows=len(raw_frame), native_rows=len(frame), path=str(file), sha256=sha(file),
                    first=str(raw_frame.index[0].date()), last=str(raw_frame.index[-1].date()),
                    source_invalid_dates=[str(d.date()) for d in raw_frame.index.difference(frame.index)])
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        rows.append(row)
        save(out / "receipts.json", rows)
        print("NATIVE_COMPRESSED", symbol, row["status"], row.get("source_rows"), row.get("native_rows"), flush=True)
        if row.get("http_status") in (403, 429):
            break


if __name__ == "__main__":
    main()
