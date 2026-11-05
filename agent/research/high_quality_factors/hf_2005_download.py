"""Download the frozen 2005 next-open shards, verify local bytes, never admit data."""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "hf_2005_open_supplement"
MANIFEST = ROOT / "HF_2005_OPEN_MANIFEST.json"
REV = "ef1551b11d8ee3e35c7521cf36deee155b43e77d"
MONTHS = [*(f"2005-{m:02d}" for m in range(2, 13)), "2006-01"]


def url(month: str) -> str:
    return f"https://huggingface.co/datasets/ggaddam/OHLCV-1m/resolve/{REV}/data/ohlcv_{month}.parquet"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def metadata(month: str) -> dict:
    response = requests.head(url(month), allow_redirects=False, timeout=30)
    response.raise_for_status()
    if response.status_code != 302 or response.headers.get("x-repo-commit") != REV:
        raise ValueError(f"unexpected pinned source response: {month}")
    expected = response.headers.get("x-linked-etag", "").strip('"')
    size = int(response.headers.get("x-linked-size", "0"))
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected) or size <= 0:
        raise ValueError(f"missing LFS metadata: {month}")
    return {"url": url(month), "sha256": expected, "bytes": size}


def create_manifest() -> None:
    if MANIFEST.exists():
        raise ValueError("manifest already exists; do not silently refresh frozen inputs")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        entries = dict(zip(MONTHS, pool.map(metadata, MONTHS)))
    body = {"source_revision": REV, "retrieved_metadata_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "protocol_sha256": sha(ROOT / "HF_2005_OPEN_SUPPLEMENT_PROTOCOL.md"),
            "source_metadata": "unauthenticated pinned resolver HEAD X-Linked-ETag SHA256 and X-Linked-Size",
            "files": entries}
    with MANIFEST.open("x") as f:
        json.dump(body, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"manifest": str(MANIFEST), "files": len(entries),
                      "bytes": sum(v["bytes"] for v in entries.values())}), flush=True)


def download_one(month: str, spec: dict) -> dict:
    path = DATA / f"{month}.parquet"
    if path.exists() and path.stat().st_size == spec["bytes"] and sha(path) == spec["sha256"]:
        return {"month": month, "status": "verified_existing"}
    partial = DATA / f"{month}.partial"
    try:
        with requests.get(spec["url"], stream=True, timeout=(30, 180),
                          headers={"Cache-Control": "no-cache"}) as response:
            response.raise_for_status()
            h = hashlib.sha256()
            size = 0
            with partial.open("wb") as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        h.update(chunk)
                        f.write(chunk)
                        size += len(chunk)
        if h.hexdigest() != spec["sha256"] or size != spec["bytes"]:
            raise ValueError("downloaded bytes did not match pinned source metadata")
        os.replace(partial, path)
        return {"month": month, "status": "verified", "bytes": size}
    except Exception as exc:
        return {"month": month, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}


def download() -> None:
    manifest = json.loads(MANIFEST.read_text())
    if manifest.get("source_revision") != REV or set(manifest.get("files", {})) != set(MONTHS):
        raise ValueError("unexpected manifest")
    DATA.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(download_one, m, manifest["files"][m]) for m in MONTHS]
        failures = []
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            print(json.dumps(result), flush=True)
            if result["status"] == "failed":
                failures.append(result["month"])
    if failures:
        raise SystemExit(f"unavailable shards: {', '.join(sorted(failures))}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--metadata"]:
        create_manifest()
    elif sys.argv[1:] == ["--download"]:
        download()
    else:
        raise SystemExit("usage: hf_2005_download.py --metadata | --download")
