"""Assemble an inspectable supplement catalog and unresolved-input queue."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data/public_backfill_20261104"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def main():
    names = ["gap_inventory_receipt.json", "JOHNBRICK_DOWNLOAD_RECEIPT.json",
             "JOHNBRICK_SOURCE_RECEIPT.json", "JOHNBRICK_AUDIT_RECEIPT.json",
             "JOHNBRICK_ADDITIONS_VERIFICATION.json",
             "AZURE_PRICE_BACKFILL_RECEIPT.json", "AZURE_PRICE_CANDIDATE_EXPORT.json",
             "AZURE_INDEPENDENT_VERIFICATION.json", "identity_sources/profile_receipt.json",
             "identity_sources/azure_actions_manifest.json",
             "identity_sources/oos_event_gap_classification.json"]
    docs = {name: json.loads((HERE / name).read_text()) for name in names}
    hashes = {name: sha(HERE / name) for name in names}
    inventory = docs[names[0]]
    price = docs["AZURE_PRICE_BACKFILL_RECEIPT.json"]
    export = docs["AZURE_PRICE_CANDIDATE_EXPORT.json"]
    verified = docs["AZURE_INDEPENDENT_VERIFICATION.json"]
    if verified["candidate_export_rows_verified"] != export["rows"]:
        raise ValueError("independent export verification mismatch")
    gapmeta = inventory["outputs"]["missing_open_pairs.csv"]
    gapfile = ROOT / gapmeta["path"]
    if sha(gapfile) != gapmeta["sha256"]:
        raise ValueError("gap input changed")
    with gapfile.open(newline="") as f:
        rows = list(csv.DictReader(f))
    records = {(r["target_label"], r["date"]): r for r in price["records"]}
    events = {(r["source_label"], r["missing_open_date"]): r for r in
              docs["identity_sources/oos_event_gap_classification.json"]["events"]}
    if len(records) != len(rows) or set(records) != {(r["ticker"], r["next_session"]) for r in rows}:
        raise ValueError("candidate records do not cover original missing inputs exactly")
    for row in rows:
        key = (row["ticker"], row["next_session"])
        r = records[key]
        candidates = [m["blob_name"] for m in r["matches"]
                      if m["category"] == "positive_0930_adjusted_open"]
        row.update(candidate_coverage=r["category"], candidate_count=len(candidates),
                   candidate_files="|".join(candidates),
                   event_explanation=events.get(key, {}).get("classification", ""),
                   price_basis="split_and_dividend_adjusted" if candidates else "",
                   identity_status="UNVERIFIED", account_admission="NOT_ADMITTED")
    out = DATA / "coverage_status.csv"
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    catalog = {
        "as_of_date": "2026-11-04", "task": "Download publicly accessible missing-data supplements",
        "status": "PARTIAL_DATA_SUPPLEMENT_COMPLETE_FULL_RESEARCH_DATA_NOT_COMPLETE",
        "original_missing_open_pairs": len(rows),
        "pairs_with_source_price_candidates": sum(r["candidate_count"] > 0 for r in rows),
        "pairs_without_positive_source_candidate": sum(r["candidate_count"] == 0 for r in rows),
        "pairs_with_event_explanations": sum(bool(r["event_explanation"]) for r in rows),
        "candidate_coverage": dict(Counter(r["candidate_coverage"] for r in rows)),
        "unresolved_endpoint_pairs": inventory["missing_endpoint_pairs"],
        "outputs": {
            "price_candidates": export["outputs"],
            "coverage_status": {"path": str(out.relative_to(ROOT)), "rows": len(rows), "sha256": sha(out)},
            "original_gap_inventory": inventory["outputs"],
        },
        "source_receipts": [{"path": name, "sha256": hashes[name]} for name in names],
        "remaining_requirements": [
            "Historical security identity and explicit cross-source mappings",
            "Unadjusted executable opening prices; intraday adjusted opens remain separate",
            "Complete corporate actions, final delisting consideration, and cash/stock delivery timing",
            "Historical data availability/vintages and completeness for the original all-US scope",
            "Missing lookback endpoints; some may reflect legitimate pre-listing dates",
        ],
        "notes": [
            "Original research inputs were not overwritten or silently spliced.",
            "Source-label candidates are usable as an inspectable supplemental table, not admitted account inputs.",
            "Event explanations are retrospective; no replacement prices were fabricated.",
            "No factor returns, backtest, orders, or production activation were performed.",
        ],
    }
    for name in names:
        if sha(HERE / name) != hashes[name]:
            raise ValueError(f"source receipt changed: {name}")
    (HERE / "DATA_CATALOG.json").write_text(json.dumps(catalog, indent=2) + "\n")
    print(json.dumps({k: v for k, v in catalog.items() if k not in {"source_receipts", "outputs", "remaining_requirements", "notes"}}, indent=2))


if __name__ == "__main__":
    main()
