"""Cached filing metadata to native issuer-event presence snapshots; no returns."""

from collections import Counter
from pathlib import Path

import pandas as pd

from common import HERE, ROOT, read, save, sha
from backtest.loaders.sec_nt_filings import build_nt_corpus, nt_filing_snapshots


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = read(protocol["parent_prepared"])["markets"]["US"]
    labels = parent["calendars"]["monthly"]["decisions"]
    clocks_path = HERE.parent / "financial_factor_expansion_20261105_v1/formation/decisions.json"
    clocks = read(clocks_path)
    decisions = pd.DataFrame([dict(decision=day, decision_at=clocks[day]["asof"]) for day in labels])
    prices = pd.read_csv(protocol["price_label_path"], index_col=0, parse_dates=True, nrows=0)
    sessions = pd.DatetimeIndex(pd.read_csv(protocol["price_label_path"], usecols=[0], parse_dates=[0]).iloc[:, 0])
    members = read(protocol["issuer_plan"])["issuer_members"]
    dependencies = dict(protocol["inputs"])
    dependencies[str(clocks_path)] = sha(clocks_path)
    summary = []
    snapshots = []
    reasons = Counter()
    metadata = Counter()
    source_rows = 0
    raw_files = 0

    def admitted_file(path):
        nonlocal raw_files
        receipt_path = Path(str(path) + ".receipt.json")
        receipt = read(receipt_path)
        assert receipt["status"] == "CAPTURED" and receipt["http_status"] == 200 and sha(path) == receipt["sha256"], (
            path
        )
        assert receipt["url"] == "https://data.sec.gov/submissions/" + (
            "CIK" + path.parent.name + ".json" if path.name == "submissions.json" else path.name
        )
        dependencies[str(path)] = receipt["sha256"]
        dependencies[str(receipt_path)] = sha(receipt_path)
        raw_files += 1
        return read(path)

    for cik, names in sorted(members.items()):
        symbols = [name + ".US" for name in names if name + ".US" in prices.columns]
        if not symbols:
            continue
        path = Path(protocol["sec_raw_root"]) / cik / "submissions.json"
        submissions = admitted_file(path)
        archives = {}
        for entry in submissions["filings"].get("files", []):
            if (
                entry["filingTo"] < protocol["parameters"]["source_bounds"][0]
                or entry["filingFrom"] > protocol["parameters"]["source_bounds"][1]
            ):
                continue
            archives[entry["name"]] = admitted_file(path.parent / entry["name"])
        corpus = build_nt_corpus(submissions, archives, cik=cik, coverage_start="2022-01-01", coverage_end="2026-09-30")
        source_rows += corpus["source_rows"]
        metadata.update(chunk["status"] for chunk in corpus["chunks"])
        values = nt_filing_snapshots(corpus, decisions, sessions)
        records = values.to_dict("records")
        for row in records:
            row.update(symbols=symbols)
            # JSON null preserves unknown; no false no-news value.
            if pd.isna(row["nt_presence"]):
                row["nt_presence"] = None
            reasons[row["status"]] += 1
        snapshots.extend(records)
        summary.append(dict(**corpus, symbols=symbols, source=str(path), source_sha256=dependencies[str(path)]))
    out = HERE / "runtime/inputs"
    out.mkdir(parents=True, exist_ok=False)
    save(out / "corpora.json", summary)
    save(out / "snapshots.json", snapshots)
    owners = [
        ROOT / "agent/backtest/loaders/sec_nt_filings.py",
        ROOT / "agent/src/factors/zoo/core/neg_nt_notification_presence.py",
        Path(__file__),
    ]
    dependencies.update({str(path): sha(path) for path in owners})
    save(
        out / "receipt.json",
        dict(
            issuers=len(summary),
            issuer_decisions=len(snapshots),
            raw_filing_rows=source_rows,
            raw_files=raw_files,
            metadata_status_counts=dict(metadata),
            snapshot_status_counts=dict(reasons),
            dependencies=dependencies,
            native_owner="backtest.loaders.sec_nt_filings",
            new_SEC_requests=0,
            new_market_requests=0,
            new_dividend_requests=0,
            new_corporate_action_requests=0,
        ),
    )
    print(
        "PREPARED_NT_INPUTS",
        len(summary),
        "issuers",
        source_rows,
        "source rows",
        dict(reasons),
        dict(metadata),
        flush=True,
    )


if __name__ == "__main__":
    main()
