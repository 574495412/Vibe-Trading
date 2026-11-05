"""Download 2006--2025 public filing snapshots, verifying the pinned manifest."""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sec_ownership_snapshot_a9c886a"
REV = "a9c886a49b957fa9a8d2382985a13d123c2c2757"
BASE = f"https://huggingface.co/datasets/austin-starks/sec-ownership-disclosures/resolve/{REV}/"


def get(rel: str) -> bytes:
    request = urllib.request.Request(BASE + rel, headers={"User-Agent": "vibe-factor-research/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    manifest = get("snapshot.json")
    obj = json.loads(manifest)
    if obj.get("dataset") != "austin-starks/sec-ownership-disclosures":
        raise ValueError("unexpected manifest dataset")
    entries = {x["year"]: x["files"][0] for x in obj["tables"]["insider_filings"]["manifests"]
               if 2006 <= x["year"] <= 2025 and len(x["files"]) == 1}
    if set(entries) != set(range(2006, 2026)):
        raise ValueError("missing or multiple annual files")

    def download(year: int) -> None:
        meta = entries[year]
        path = DATA / f"{year}.parquet"
        payload = path.read_bytes() if path.exists() else get(meta["publicPath"])
        if len(payload) != meta["size"] or hashlib.sha256(payload).hexdigest() != meta["sha256"]:
            raise ValueError(f"manifest mismatch for {year}")
        if not path.exists():
            temp = path.with_suffix(".partial")
            temp.write_bytes(payload)
            os.replace(temp, path)
        print(year, len(payload), meta["sha256"], flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(download, range(2006, 2026)))
    (DATA / "snapshot.json").write_bytes(manifest)
    print("manifest", hashlib.sha256(manifest).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
