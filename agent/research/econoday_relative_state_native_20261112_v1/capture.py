"""Capture only the frozen monthly latest-publication source selections.

Source preparation, not an account simulator. No search by index sign/value.
"""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "agent"))
from backtest.loaders._http import throttled_get


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    protocol = json.loads((HERE / "protocol.json").read_text())
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest
    catalog = []
    for receipt in json.loads((HERE / "archive_receipts.json").read_text()):
        assert receipt["complete"] and receipt["status_code"] == 200
        assert sha(receipt["path"]) == receipt["captured_bytes_sha256"]
        soup = BeautifulSoup(Path(receipt["path"]).read_bytes().decode("utf-8"), "html.parser")
        for anchor in soup.select('a[href*="byshoweventarticle"]'):
            title = anchor.get_text(" ", strip=True)
            if not title:
                continue
            row = anchor.find_parent("tr").get_text(" ", strip=True)
            dates = re.findall(r"\b\d{1,2}/\d{1,2}/(?:\d{4}|\d{2})\b", row)
            assert len(dates) == 1, row
            date_format = "%m/%d/%Y" if len(dates[0].rsplit("/", 1)[1]) == 4 else "%m/%d/%y"
            day = datetime.strptime(dates[0], date_format).date()
            url = urljoin(receipt["url"], anchor["href"])
            query = parse_qs(urlparse(url).query)
            assert urlparse(url).netloc == "fidelity.econoday.com"
            assert query["cust"] == ["fidelityFIPlus"]
            assert query["year"] == [str(receipt["year"])] and day.year == receipt["year"]
            # Day end + one hour: conservative modeled clock, not first-seen.
            available = datetime.combine(day + timedelta(days=1), datetime.min.time(), ZoneInfo("America/New_York")) + timedelta(hours=1)
            catalog.append(dict(fid=query["fid"][0], source_url=url, printed_date=str(day),
                                available_at=available.astimezone(timezone.utc).isoformat(), title=title,
                                archive_sha256=receipt["captured_bytes_sha256"]))
    assert len({r["fid"] for r in catalog}) == len(catalog)
    assert len({r["printed_date"] for r in catalog}) == len(catalog)
    catalog.sort(key=lambda r: r["available_at"])
    parent = json.loads(Path(protocol["parent_prepared"]).read_text())
    clocks = json.loads(Path(protocol["decision_clocks"]).read_text())
    selections = []
    for decision in parent["markets"]["US"]["calendars"]["monthly"]["decisions"]:
        cutoff = datetime.fromisoformat(clocks[decision]["asof"])
        eligible = [r for r in catalog if datetime.fromisoformat(r["available_at"]) <= cutoff]
        latest = max(eligible, key=lambda r: r["available_at"]) if eligible else None
        selections.append(dict(decision=decision, decision_at=cutoff.isoformat(), article=latest))
    assert len(selections) == 42 and all(r["article"] for r in selections)
    save(HERE / "catalog.json", catalog)
    save(HERE / "selections.json", selections)
    selected = {r["article"]["fid"]: r["article"] for r in selections}
    receipts_path = HERE / "article_receipts.json"
    assert not receipts_path.exists(), "Preserve previous attempt; do not silently overwrite/retry"
    receipts = []
    try:
        for fid, item in sorted(selected.items(), key=lambda pair: pair[1]["available_at"]):
            assert shutil.disk_usage(HERE).free >= protocol["capture"]["minimum_free_bytes"]
            path = HERE / "runtime" / f"article_{fid}.html"
            assert not path.exists()
            response = throttled_get(item["source_url"], host_key="fidelity.econoday.com",
                                     min_interval=1.0, timeout=30.0, stream=True)
            body = bytearray()
            complete = True
            try:
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > protocol["capture"]["max_bytes"]:
                        complete = False
                        break
            finally:
                response.close()
            path.write_bytes(body)
            receipt = dict(**item, returned_url=response.url, status_code=response.status_code,
                           complete=complete, bytes=len(body), path=str(path),
                           captured_bytes_sha256=sha(path), captured_at=datetime.now(timezone.utc).isoformat())
            receipts.append(receipt)
            save(receipts_path, receipts)
            print(fid, response.status_code, len(body), flush=True)
            if response.status_code in (403, 429):
                raise RuntimeError("Source restriction; stop without retry or identity rotation")
        save(HERE / "capture_terminal.json", dict(status="complete", articles=len(receipts),
             successful=sum(r["complete"] and r["status_code"] == 200 and r["returned_url"] == r["source_url"] for r in receipts),
             finished_at=datetime.now(timezone.utc).isoformat()))
    except Exception as error:
        save(HERE / "capture_terminal.json", dict(status="failed", articles=len(receipts),
             error=f"{type(error).__name__}: {error}", finished_at=datetime.now(timezone.utc).isoformat()))
        raise


if __name__ == "__main__":
    main()
