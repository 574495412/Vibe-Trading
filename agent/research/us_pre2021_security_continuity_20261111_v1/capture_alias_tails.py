"""Reproduce alias-tail requests into a fresh stage using the native client.

The original v1 was captured in a terminal cell; its raw bytes and receipts
remain unchanged. This helper documents that client path for future refreshes.
"""
import argparse
from datetime import datetime, timezone
import re

from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get
from capture_sources import HERE, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True)
    stage = parser.parse_args().stage
    if not re.fullmatch(r"sina_alias_tails_v[2-9][0-9]*", stage):
        raise ValueError("Require a new, explicitly versioned alias-tail stage")
    out = HERE / "runtime" / stage
    out.mkdir(exist_ok=False)
    symbols = ["META", "GEN", "WTW"]
    save(out / "plan.json", dict(frozen_at=datetime.now(timezone.utc).isoformat(), symbols=symbols,
        window=["2019-01-01", "2022-12-31"], only_post_effective_rows_will_be_used=True,
        native_owner_sha256=sha(sina_loader.__file__)))
    receipts = []
    for symbol in symbols:
        row = dict(symbol=symbol)
        try:
            response = throttled_get(sina_loader._BASE_URL, host_key=sina_loader._HOST_KEY,
                min_interval=sina_loader.resolve_min_interval(sina_loader._MIN_INTERVAL_ENV, sina_loader._DEFAULT_MIN_INTERVAL),
                params={"symbol":symbol}, headers={"Referer":"https://stock.finance.sina.com.cn/"})
            path = out / (symbol + ".jsonp")
            path.write_bytes(response.content)
            row.update(http_status=response.status_code, raw_path=str(path), raw_sha256=sha(path))
            response.raise_for_status()
            bars = sina_loader._strip_jsonp(response.text)
            frame = sina_loader._bars_to_frame(bars, "2019-01-01", "2022-12-31")
            if frame is None or frame.empty:
                row.update(status="no_requested_window_history", raw_bars=len(bars))
            else:
                file = out / (symbol + ".csv")
                frame.to_csv(file, index_label="date")
                row.update(status="captured", path=str(file), sha256=sha(file), rows=len(frame),
                    first=str(frame.index[0].date()), last=str(frame.index[-1].date()))
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        if row.get("http_status") in (403, 429):
            break


if __name__ == "__main__":
    main()
