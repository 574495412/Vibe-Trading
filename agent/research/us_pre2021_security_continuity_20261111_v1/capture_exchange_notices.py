"""Preserve exchange transfer notices; quote start dates are not IPO dates."""
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

from capture_sources import HERE, save, sha

URLS = {
    "ROP": "https://www.nasdaqtrader.com/TraderNews.aspx?id=dtn2023-9",
    "COO": "https://www.nasdaqtrader.com/TraderNews.aspx?id=dtn2023-17",
}


def main():
    out = HERE / "runtime/exchange_sources_v1"
    out.mkdir(exist_ok=False)
    receipts = []
    for symbol, url in URLS.items():
        row = dict(symbol=symbol, url=url, captured_at=datetime.now(timezone.utc).isoformat())
        try:
            response = requests.get(url, timeout=25)
            path = out / (symbol + ".html")
            path.write_bytes(response.content)
            row.update(path=str(path), sha256=sha(path), http_status=response.status_code)
            response.raise_for_status()
            text = BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True)
            required = [symbol, "maintain historical data", "July 6, 2023" if symbol == "ROP" else "September 26, 2023"]
            assert all(token.casefold() in text.casefold() for token in required)
            text_path = out / (symbol + ".txt")
            text_path.write_text(text)
            row.update(status="exchange_notice_captured", text_path=str(text_path), text_sha256=sha(text_path),
                source_window_not_an_ipo=True, sina_reset_cause_certified=False)
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print("EXCHANGE_SOURCE", symbol, row["status"], flush=True)


if __name__ == "__main__":
    main()
