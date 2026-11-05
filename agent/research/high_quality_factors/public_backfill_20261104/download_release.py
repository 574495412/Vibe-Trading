"""Download GitHub release data without executing repository code.

Capture release metadata first; require its advertised SHA-256 and size for
every file. Existing matching local assets are reused, never overwritten.
This establishes byte identity, not financial-data fitness or licensing.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
DEST = BASE / "data/public_backfill_20261104/johnbrick"
API = "https://api.github.com/repos/Johnbrick123/sp500-data/releases/tags/data"
NAMES = {"prices.parquet", "members.parquet", "membership_intervals.parquet",
         "no_trade_days.csv", "exit_gaps.csv", "crsp_identity.csv",
         "verification_report.txt", "recycled_tickers.csv"}


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Vibe-Trading-public-data-research"}), timeout=60)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    metadata = DEST / "release_metadata.json"
    if not metadata.exists():
        with get(API) as r:
            metadata.write_bytes(r.read())
    release = json.loads(metadata.read_text())
    assets = [a for a in release["assets"] if a["name"] in NAMES]
    if {a["name"] for a in assets} != NAMES:
        raise ValueError("missing required release assets")

    def download(a):
        path = DEST / a["name"]
        expected = a.get("digest", "")
        if not expected.startswith("sha256:"):
            raise ValueError("GitHub SHA-256 absent")
        expected = expected.split(":", 1)[1]
        old = BASE / "data/sp500_20261031" / a["name"]
        method = "download"
        if path.exists():
            method = "existing_verified_file"
        elif old.exists() and old.stat().st_size == a["size"] and sha(old) == expected:
            shutil.copyfile(old, path)
            method = "reused_identical_previous_download"
        else:
            tmp = path.with_suffix(path.suffix + ".part")
            with get(a["browser_download_url"]) as r, tmp.open("wb") as f:
                shutil.copyfileobj(r, f, length=1024 * 1024)
            if tmp.stat().st_size != a["size"] or sha(tmp) != expected:
                raise ValueError(f"download integrity mismatch: {a['name']}")
            tmp.replace(path)
        if path.stat().st_size != a["size"] or sha(path) != expected:
            raise ValueError(f"existing file integrity mismatch: {a['name']}")
        row = {"name": a["name"], "url": a["browser_download_url"], "asset_id": a["id"],
               "upstream_updated_at": a["updated_at"], "bytes": a["size"], "sha256": expected,
               "path": str(path.relative_to(BASE)), "method": method,
               "verified_utc": datetime.now(timezone.utc).isoformat()}
        print(json.dumps({"verified": a["name"], "bytes": a["size"], "method": method}), flush=True)
        return row

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(download, assets))
    receipt = {"source": API, "release_id": release["id"], "release_tag": release["tag_name"],
               "release_mutable": True, "metadata_sha256": sha(metadata), "assets": rows,
               "license": "Underlying data redistribution rights unresolved; local research only.",
               "admission": "NOT_ADMITTED; coverage and semantics require separate checks."}
    (ROOT / "JOHNBRICK_DOWNLOAD_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
