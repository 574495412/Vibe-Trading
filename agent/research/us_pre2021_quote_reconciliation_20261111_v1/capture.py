"""Collect actual alternate quote objects and original issuer notices."""
from datetime import datetime, timezone
import os
import sys

import requests
from bs4 import BeautifulSoup

from common import HERE, ROOT, PRIOR, read, save, sha
from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get


def main():
    protocol = read(HERE / "protocol.json")
    out = HERE / "runtime/sources_v1"
    out.mkdir(exist_ok=False)
    receipts = []
    for index, url in enumerate(protocol["original_documents"]):
        row = dict(kind="original_notice", url=url, captured_at=datetime.now(timezone.utc).isoformat())
        try:
            response = requests.get(url, timeout=25)
            path = out / ("notice_" + str(index) + ".html")
            path.write_bytes(response.content)
            row.update(path=str(path), sha256=sha(path), http_status=response.status_code)
            response.raise_for_status()
            if response.content.startswith(b"%PDF"):
                row["needs_native_document_parse"] = True
            else:
                text = BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True)
                text_path = path.with_suffix(".txt")
                text_path.write_text(text)
                row.update(text_path=str(text_path), text_sha256=sha(text_path))
            row["status"] = "captured"
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print("RECONCILE_SOURCE", index, row["status"], flush=True)
    for symbol in ("PARA", "CBS"):
        row = dict(kind="Sina_native_quote", symbol=symbol)
        try:
            response = throttled_get(sina_loader._BASE_URL, host_key=sina_loader._HOST_KEY,
                min_interval=sina_loader.resolve_min_interval(sina_loader._MIN_INTERVAL_ENV, sina_loader._DEFAULT_MIN_INTERVAL),
                params={"symbol":symbol}, headers={"Referer":"https://stock.finance.sina.com.cn/"})
            path = out / (symbol + ".jsonp")
            path.write_bytes(response.content)
            row.update(raw_path=str(path), raw_sha256=sha(path), http_status=response.status_code)
            response.raise_for_status()
            bars = sina_loader._strip_jsonp(response.text)
            frame = sina_loader._bars_to_frame(bars, *protocol["quote_window"])
            if frame is None or frame.empty:
                row.update(status="no_requested_window_history", raw_bars=len(bars))
            else:
                path = out / (symbol + ".csv")
                frame.to_csv(path, index_label="date")
                row.update(status="captured", path=str(path), sha256=sha(path), rows=len(frame),
                    first=str(frame.index[0].date()), last=str(frame.index[-1].date()))
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print("RECONCILE_ALIAS", symbol, row["status"], row.get("rows"), flush=True)
        if row.get("http_status") in (403, 429):
            break
    sys.path.insert(0, str(PRIOR))
    from capture_quotes import LongbridgeLoader
    loader = LongbridgeLoader()
    for symbol, days in protocol["exceptions"].items():
        if symbol == "VIAC":
            continue
        for day in days:
            row = dict(kind="Longbridge_targeted_NoAdjust", symbol=symbol, date=day)
            try:
                frame = loader.fetch([symbol + ".US"], day, day, interval="1D").get(symbol + ".US")
                if frame is None or frame.empty:
                    raise ValueError("No requested provider history")
                path = out / (symbol + "_" + day + ".csv")
                frame.to_csv(path, index_label="date")
                row.update(status="captured", path=str(path), sha256=sha(path), rows=len(frame))
            except Exception as error:
                row.update(status="failure_retained", error_type=type(error).__name__)
            receipts.append(row)
            save(out / "receipts.json", receipts)
            print("RECONCILE_TARGET", symbol, day, row["status"], flush=True)


if __name__ == "__main__":
    main()
