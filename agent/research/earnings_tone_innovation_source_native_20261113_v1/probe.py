"""Read cached source identities only; never inspect sentiment/labels/returns."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from backtest.loaders.sec_earnings_sequence import build_earnings_sequence, admit_earnings_predecessor

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["dependencies"].items():
        assert sha(path) == digest, path
    manifest = read(protocol["text_manifest"])
    events = defaultdict(list)
    for event in manifest["events"]:
        events[event["cik"]].append(event)
    keys = {e["key"] for e in manifest["events"]}
    parent_receipt = read(protocol["nt_source_receipt"])
    dependencies = dict(protocol["dependencies"])
    corpora, pairs = [], []
    files = source_rows = 0
    counts = Counter()

    def cached(path):
        nonlocal files
        receipt = read(str(path) + ".receipt.json")
        assert str(path) in parent_receipt["dependencies"]
        assert receipt["status"] == "CAPTURED" and receipt["http_status"] == 200
        assert sha(path) == parent_receipt["dependencies"][str(path)] == receipt["sha256"]
        assert receipt["url"] == "https://data.sec.gov/submissions/" + (
            "CIK" + path.parent.name + ".json" if path.name == "submissions.json" else path.name)
        dependencies[str(path)] = receipt["sha256"]
        dependencies[str(path) + ".receipt.json"] = sha(str(path) + ".receipt.json")
        files += 1
        return read(path)

    for cik, selected in sorted(events.items()):
        path = Path(protocol["sec_raw_root"]) / cik / "submissions.json"
        submissions = cached(path)
        lo, hi = protocol["bounds"]
        archives = {r["name"]: cached(path.parent / r["name"])
                    for r in submissions["filings"].get("files", [])
                    if r["filingTo"] >= lo and r["filingFrom"] <= hi}
        corpus = build_earnings_sequence(submissions, archives, cik=cik, coverage_start=lo, coverage_end=hi)
        corpora.append(corpus)
        source_rows += corpus["source_rows"]
        for event in selected:
            pair = admit_earnings_predecessor(corpus, event, captured_keys=keys)
            counts[pair["reason"] or "paired_upper_bound"] += 1
            pairs.append(dict(current=event, **pair))
    assert len(pairs) == manifest["unique_events"] == 7459
    by_decision = defaultdict(lambda: Counter())
    for pair in pairs:
        for decision in pair["current"]["decisions"]:
            by_decision[decision][pair["reason"] or "paired_upper_bound"] += len(pair["current"]["symbols"])
    output = HERE / "runtime"
    save(output / "source_corpora.json", corpora)
    save(output / "predecessor_pairs.json", pairs)
    save(output / "decision_source_support.json", dict(sorted(by_decision.items())))
    for path in [HERE / "protocol.json", Path(__file__), *[HERE.parents[2] / v for v in protocol["source_owners"]]]:
        dependencies[str(path)] = sha(path)
    result = dict(status="source_pairing_preflight_complete", completed_at=datetime.now(timezone.utc).isoformat(),
                  source_files=files, source_rows=source_rows, issuers=len(corpora), unique_selected_events=len(pairs),
                  original_decisions=len(by_decision), counts=dict(counts),
                  text_scoring_success_inspected=False, price_or_return_labels_inspected=False,
                  quarterly_identity_certified=False, historical_first_seen_certified=False,
                  native_factor_analysis_calls=0, native_accounts=0, sqlite_benches=0,
                  new_sec_requests=0, new_price_bar_requests=0, new_registry_definitions=0,
                  financial_validation_pending_complete_frozen_text_corpus=True,
                  production_eligible=False, goal_complete=False, dependencies=dependencies)
    save(HERE / "results.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "dependencies"}), flush=True)


if __name__ == "__main__":
    main()
