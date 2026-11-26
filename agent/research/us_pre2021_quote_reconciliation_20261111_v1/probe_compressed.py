"""Retain two original compressed source objects before native integration."""
from datetime import datetime, timezone
from backtest.loaders._http import throttled_get
from common import HERE, save, sha


def main():
    out = HERE / "runtime/compressed_probe_v1"
    out.mkdir(exist_ok=False)
    names = ["AAPL", "VIAC"]
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(), symbols=names,
        endpoint="https://finance.sina.com.cn/staticdata/us/{symbol}", raw_no_adjustment=True,
        only_source_bytes_collected=True, no_remote_javascript_evaluated=True,
        same_producer_not_independent_vendor=True))
    rows = []
    for symbol in names:
        url = "https://finance.sina.com.cn/staticdata/us/" + symbol
        row = dict(symbol=symbol, url=url)
        try:
            response = throttled_get(url, host_key="sina", min_interval=0.5,
                                     headers={"Referer":"https://stock.finance.sina.com.cn/"})
            path = out / (symbol + ".js")
            path.write_bytes(response.content)
            row.update(path=str(path), sha256=sha(path), http_status=response.status_code, bytes=len(response.content))
            response.raise_for_status()
            row["status"] = "captured"
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        rows.append(row)
        save(out / "receipts.json", rows)
        print("COMPRESSED_PROBE", symbol, row["status"], row.get("bytes"), flush=True)
        if row.get("http_status") in (403,429):
            break


if __name__ == "__main__":
    main()
