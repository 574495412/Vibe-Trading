"""Read only pre-existing hashed SEC metadata; no prices, labels or account."""

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = read(HERE / "protocol.json")
    assert sha(p["source_receipt"]) == p["source_receipt_sha256"]
    receipt = read(p["source_receipt"])
    source_paths = [Path(name) for name in receipt["dependencies"]
                    if "/sec_raw/" in name and name.endswith(".json") and not name.endswith(".receipt.json")]
    assert source_paths
    start, end = p["source_bounds"]
    groups = {}
    unknown_schema = []
    rows, original, with_items = 0, 0, 0
    categories = Counter()
    for path in source_paths:
        assert sha(path) == receipt["dependencies"][str(path)]
        raw = read(path)
        table = raw["filings"]["recent"] if path.name == "submissions.json" else raw
        n = len(table["form"])
        rows += n
        if "items" not in table or len(table["items"]) != n:
            unknown_schema.append(str(path))
            continue
        for i, form in enumerate(table["form"]):
            if form != "8-K" or not start <= table["filingDate"][i] <= end:
                continue
            original += 1
            items = str(table["items"][i])
            tokens = items.split(",") if items else []
            with_items += bool(tokens)
            categories.update(tokens)
            if "1.01" not in tokens or "2.02" in tokens:
                continue
            cik = path.parent.name
            accession = table["accessionNumber"][i]
            event = dict(cik=cik, accession=accession, form=form, filing_date=table["filingDate"][i],
                         acceptance=table["acceptanceDateTime"][i], items=items,
                         document=table["primaryDocument"][i])
            key = (cik, accession)
            if key not in groups:
                groups[key] = []
            if event not in groups[key]:
                groups[key].append(event)
    candidates = [dict(**versions[0], conflicting_versions=len(versions) != 1) for versions in groups.values()]
    issuers = Counter(row["cik"] for row in candidates)
    years = Counter(row["filing_date"][:4] for row in candidates)
    out = dict(completed_at=datetime.now(timezone.utc).isoformat(),raw_files_hash_checked=len(source_paths),
               raw_rows=rows, original_8k_rows_in_bounds=original, rows_with_item_metadata=with_items,
               all_item_category_row_counts=dict(categories), schema_missing_paths=unknown_schema,
               candidate_non_earnings_1_01_accessions=len(candidates), issuers_with_candidates=len(issuers),
               candidate_year_counts=dict(sorted(years.items())), conflicting_candidate_accessions=sum(r["conflicting_versions"] for r in candidates),
               candidate_events=candidates, candidate_counts_not_native_admitted=True,
               labels_or_returns_loaded=False,new_market_requests=0,new_sec_requests=0,
               native_factor_analysis_calls=0,native_accounts=0,actual_initial_benches=0,goal_complete=False)
    (HERE / "inventory.json").write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({k:v for k,v in out.items() if k not in {"candidate_events", "all_item_category_row_counts"}},indent=2))


if __name__ == "__main__":
    main()
