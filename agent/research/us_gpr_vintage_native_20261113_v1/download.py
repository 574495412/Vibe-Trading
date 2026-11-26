"""Finite pinned public author downloads; no retries or identity rotation."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import shutil
import threading

import requests

from common import HERE, read, save, sha


def main():
    plan = read(HERE / "download_plan.json")
    assert plan["protocol_sha256"] == sha(HERE / "protocol.json")
    out = HERE / "runtime/source"
    out.mkdir(parents=True, exist_ok=False)
    assert not (HERE / "source_receipts.json").exists()
    stop = threading.Event()
    receipts = {}

    def fetch(vintage):
        if stop.is_set():
            return vintage, dict(status=None, error="stopped_after_access_restriction", protocol_sha256=plan["protocol_sha256"])
        if shutil.disk_usage(HERE).free < 2 * 1024**3:
            stop.set()
            return vintage, dict(status=None, error="disk_floor_2GiB", protocol_sha256=plan["protocol_sha256"])
        name = "data_gpr_daily_recent_" + vintage.replace("-", "") + ".dta"
        url = f"https://raw.githubusercontent.com/iacoviel/iacoviel.github.io/{plan['commit']}/gpr_archive_files/{name}"
        record = dict(url=url, vintage=vintage, protocol_sha256=plan["protocol_sha256"],
                      started_at=datetime.now(timezone.utc).isoformat())
        try:
            response = requests.get(url, timeout=40)
            if response.status_code in (403, 429):
                stop.set()
            path = out / name
            path.write_bytes(response.content)
            record.update(status=response.status_code, path=str(path), bytes=len(response.content), sha256=sha(path),
                          finished_at=datetime.now(timezone.utc).isoformat())
        except requests.RequestException as exc:
            record.update(status=None, error=str(exc), finished_at=datetime.now(timezone.utc).isoformat())
        return vintage, record

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fetch, v) for v in plan["vintages"]]
        for future in as_completed(futures):
            vintage, record = future.result()
            receipts[vintage] = record
            save(HERE / "source_receipts.json", receipts)
            print(vintage, record["status"], record.get("bytes", record.get("error")), flush=True)
    save(HERE / "download_completion.json", dict(expected=len(plan["vintages"]), processed=len(receipts),
         http_200=sum(r["status"] == 200 for r in receipts.values()), stop_after_restriction_or_disk=stop.is_set(),
         retries=0, api_requests=0, market_quotes_requests=0, dividend_action_requests=0))


if __name__ == "__main__":
    main()
