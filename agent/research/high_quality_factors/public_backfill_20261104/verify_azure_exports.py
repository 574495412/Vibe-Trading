"""Independent standard-library CSV reconstruction of source candidate exports."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data/public_backfill_20261104/price_sources"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def main():
    inventory_path = HERE / "gap_inventory_receipt.json"
    source_path = HERE / "AZURE_PRICE_BACKFILL_RECEIPT.json"
    export_path = HERE / "AZURE_PRICE_CANDIDATE_EXPORT.json"
    inventory, source, export = [json.loads(p.read_text()) for p in
                                 (inventory_path, source_path, export_path)]
    pinned = {p: sha(p) for p in (inventory_path, source_path, export_path, Path(__file__))}
    gap_meta = inventory["outputs"]["missing_open_pairs.csv"]
    gaps_path = ROOT / gap_meta["path"]
    assert sha(gaps_path) == gap_meta["sha256"]
    pinned[gaps_path] = gap_meta["sha256"]
    with gaps_path.open(newline="") as f:
        gaps = list(csv.DictReader(f))
    expected_gap_keys = {(r["ticker"], r["next_session"]) for r in gaps}
    assert len(expected_gap_keys) == len(gaps) == 5383
    listing_path = DATA / "FirstRate30min_listing.json"
    assert sha(listing_path) == source["listing_sha256"]
    pinned[listing_path] = source["listing_sha256"]
    listing = json.loads(listing_path.read_text())
    listing_by_label = defaultdict(list)
    for rec in listing:
        listing_by_label[Path(rec["name"]).name.removesuffix("_30min.txt")].append(rec["name"])
    file_targets = defaultdict(set)
    gap_files = {}
    signals = {}
    for row in gaps:
        bare = re.sub(r"-[0-9]{6}$", "", row["ticker"])
        files = listing_by_label[bare] + listing_by_label[bare + "-DELISTED"]
        key = (row["ticker"], row["next_session"])
        gap_files[key] = files
        signals[key] = row["signal_date"]
        for file in files:
            file_targets[file].add(row["next_session"])
    receipts = {r["blob_name"]: r for r in source["files"]}
    assert set(receipts) == set(file_targets)
    observed = {}
    raw_rows = 0
    for file, dates in file_targets.items():
        meta = receipts[file]
        path = ROOT / meta["file"]
        assert sha(path) == meta["sha256"]
        byday = defaultdict(list)
        with path.open(newline="") as f:
            for row in csv.reader(f):
                raw_rows += 1
                if len(row) != 6:
                    raise ValueError(f"Unexpected raw column count in {file}")
                # Parse only candidate dates; the complete file is still read.
                if row[0][:10] not in dates:
                    continue
                timestamp = datetime.fromisoformat(row[0])
                if timestamp.hour == 9 and timestamp.minute == 30 and timestamp.second == 0:
                    byday[timestamp.date().isoformat()].append(row)
        assert sha(path) == meta["sha256"]
        for date in dates:
            rows = byday[date]
            if len(rows) == 1:
                value = float(rows[0][1])
                if math.isfinite(value) and value > 0:
                    observed[(file, date)] = rows[0]
    expected = {}
    categories = Counter()
    for key, files in gap_files.items():
        hits = [file for file in files if (file, key[1]) in observed]
        categories["no_candidate_file" if not files else
                   "multiple_positive_candidate_files" if len(hits) > 1 else
                   "one_positive_candidate_file" if hits else
                   "candidate_file_without_positive_0930"] += 1
        for file in hits:
            expected[(key[0], key[1], file)] = observed[(file, key[1])]
    assert dict(categories) == source["counts"]["categories"]
    parquet_meta = next(x for x in export["outputs"] if x["path"].endswith(".parquet"))
    parquet = ROOT / parquet_meta["path"]
    assert sha(parquet) == parquet_meta["sha256"]
    pinned[parquet] = parquet_meta["sha256"]
    rows = pq.read_table(parquet).to_pylist()
    actual = {(r["target_label"], r["session"], r["source_blob"]): r for r in rows}
    assert len(actual) == len(rows) == len(expected)
    assert set(actual) == set(expected)
    for key, raw in expected.items():
        row = actual[key]
        assert row["source_timestamp"] == raw[0]
        assert row["signal_date"] == signals[key[:2]]
        assert row["source_sha256"] == receipts[key[2]]["sha256"]
        for index, field in enumerate(("open", "high", "low", "close", "volume"), start=1):
            assert math.isclose(float(row[field]), float(raw[index]), rel_tol=1e-12, abs_tol=1e-12)
        assert row["identity_status"] == "UNVERIFIED_LABEL_HEURISTIC"
        assert row["admission_status"] == "NOT_ADMITTED"
        assert row["execution_status"] == "NOT_VERIFIED_EXECUTABLE_OPEN"
    csv_meta = next(x for x in export["outputs"] if x["path"].endswith(".csv"))
    csv_path = ROOT / csv_meta["path"]
    assert sha(csv_path) == csv_meta["sha256"]
    pinned[csv_path] = csv_meta["sha256"]
    with csv_path.open(newline="") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == len(expected)
    assert {(r["target_label"], r["session"], r["source_blob"]) for r in csv_rows} == set(expected)
    assert raw_rows == source["counts"]["downloaded_rows"]
    assert len(rows) == export["rows"]
    for path, digest in pinned.items():
        assert sha(path) == digest
    result = {
        "status": "INDEPENDENT_SOURCE_EXPORT_RECONSTRUCTION_PASS_NOT_ADMISSION",
        "method": "stdlib csv.reader plus datetime; independently rebuilt filename heuristic from pinned gap CSV and blob listing; compared every candidate key and OHLCV value",
        "input_gap_pairs": len(gaps), "source_files_read": len(receipts),
        "source_rows_scanned": raw_rows, "candidate_export_rows_verified": len(rows),
        "target_label_session_pairs": len({key[:2] for key in expected}),
        "categories": dict(categories), "numeric_tolerance": "rel_tol=1e-12, abs_tol=1e-12",
        "sha256": {str(p.relative_to(ROOT)): digest for p, digest in pinned.items()},
        "limitations": ["Agreement verifies extraction and counts, not the mirror's rights, accuracy or historical identity.",
                        "Adjusted 30-minute observations are not admitted unadjusted executable opens.",
                        "No strategy return or account was calculated."]}
    (HERE / "AZURE_INDEPENDENT_VERIFICATION.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("sha256", "limitations")}, indent=2))


if __name__ == "__main__":
    main()
