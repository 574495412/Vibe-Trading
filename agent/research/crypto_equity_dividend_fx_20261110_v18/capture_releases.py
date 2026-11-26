"""Capture official dated H.10 pages; no schedule-generated publication dates."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent


def capture(day):
    out = HERE / "sources/releases" / day
    receipt = out / "receipt.json"
    if receipt.exists():
        old = json.loads(receipt.read_text())
        assert hashlib.sha256((out / "original.html").read_bytes()).hexdigest() == old["sha256"]
        return old
    out.mkdir(parents=True, exist_ok=False)
    url = f"https://www.federalreserve.gov/releases/h10/{day}/"
    row = {"archive_key": day, "url": url, "captured_at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        response = requests.get(url, timeout=40)
        (out / "original.html").write_bytes(response.content)
        row.update(http_status=response.status_code, response_url=response.url,
                   path=str(out / "original.html"), sha256=hashlib.sha256(response.content).hexdigest(),
                   status="captured" if response.status_code == 200 else "failed_http")
    except Exception as exc:
        row.update(status="failed_transport", error=str(exc))
    receipt.write_text(json.dumps(row, indent=2) + "\n")
    return row


def main():
    dates = json.loads((HERE / "sources/h10_release_dates.json").read_text())
    selected = sorted({d for year in dates for month in year["Months"] for d in month["Dates"]
                       if "20171101" <= d <= "20261005"})
    (HERE / "sources/releases").mkdir(exist_ok=False)
    rows = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {pool.submit(capture, day): day for day in selected}
        for future in as_completed(pending):
            rows.append(future.result())
            if len(rows) % 40 == 0:
                print("CAPTURED", len(rows), "of", len(selected), "HTTP_OK", sum(r["status"] == "captured" for r in rows), flush=True)
    rows.sort(key=lambda r: r["archive_key"])
    (HERE / "release_capture_receipts.json").write_text(json.dumps(rows, indent=2) + "\n")
    print("DONE", len(rows), "OK", sum(r["status"] == "captured" for r in rows), flush=True)


if __name__ == "__main__":
    main()
