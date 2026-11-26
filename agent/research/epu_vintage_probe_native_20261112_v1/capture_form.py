"""Bounded capture of the public ALFRED historical-vintage download form."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "agent"))
from backtest.loaders._http import throttled_get


def main():
    url = "https://alfred.stlouisfed.org/series/downloaddata?seid=USEPUINDXD"
    receipt_path = HERE / "form_receipt.json"
    assert not receipt_path.exists(), "Preserve attempts; no silent retries"
    receipt = dict(url=url, requested_at=datetime.now(timezone.utc).isoformat())
    try:
        response = throttled_get(url, host_key="alfred.stlouisfed.org", min_interval=1.0, timeout=(5, 20), stream=True)
        data = bytearray()
        complete = True
        try:
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data) > 3 * 1024**2:
                    complete = False
                    break
        finally:
            response.close()
        path = HERE / "runtime/alfred_download_form.html"
        path.write_bytes(data)
        receipt.update(status=response.status_code, returned_url=response.url, complete=complete,
                       path=str(path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        if response.status_code in (403, 429):
            receipt["restriction_stop_no_retry_or_identity_rotation"] = True
    except Exception as error:
        receipt.update(status=None, complete=False, error=f"{type(error).__name__}: {error}")
    receipt["finished_at"] = datetime.now(timezone.utc).isoformat()
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({k: v for k, v in receipt.items() if k not in {"path"}}))


if __name__ == "__main__":
    main()
