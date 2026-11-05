"""Post-hoc label/issuer multiplicity audit; not a security crosswalk."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUTS = {
    ROOT / "data/layline_insider_v430/intersection_pairs.json": "3872de49c287c4a58158095bb658d555235c1ab99f785e501a868dea27987fbc",
    ROOT / "LAYLINE_HF_CMU_INTERSECTION_RECEIPT.json": "4a65d40ea06440f186081a442b91a9a95014c1281a7f4420e7c4dc25ab30adca",
    ROOT / "HF_2005_LABEL_DIAGNOSTIC_RECEIPT.json": "4c35bd0492287abb0d37b6a4b08c193a86a0c65f649ddd05f2fd5350aa58e35b",
}
PROTOCOL = ROOT / "CANDIDATE_2005_DISTINCT_PROTOCOL.md"
GOOD = "one_no_excluded_rows_under_relaxed_rule"
ONE = {GOOD, "one_with_excluded_rows_under_relaxed_rule"}
CLASSES = ONE | {"NONE", "MULTIPLE_ISSUERS_OBSERVED"}
PRICES = {"agree", "disagree", "cmu_file_missing", "cmu_date_missing"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs():
    for path, expected in INPUTS.items():
        if digest(path) != expected:
            raise ValueError(f"input hash mismatch: {path.name}")


def analyze(rows: list[dict], summary: dict) -> dict:
    if not isinstance(rows, list) or len(rows) != 713:
        raise ValueError("expected exactly 713 input rows")
    seen = set()
    group_by_source = defaultdict(list)
    sources_by_candidate = defaultdict(set)
    table = defaultdict(Counter)
    months = defaultdict(list)
    for row in rows:
        signal = date.fromisoformat(row["signal_date"])
        execution = date.fromisoformat(row["next_session"])
        if signal.year != 2005 or execution <= signal:
            raise ValueError("invalid signal/execution date")
        source, candidate = row["source_label"], row["candidate"]
        if not all(isinstance(s, str) and s and s == s.strip() for s in (source, candidate)):
            raise ValueError("invalid source/candidate label")
        key = (row["signal_date"], source, candidate)
        if key in seen:
            raise ValueError("duplicate pair")
        seen.add(key)
        cls, status, ciks = row["issuer_class"], row["price_status"], row["issuer_ciks"]
        if cls not in CLASSES or status not in PRICES or not isinstance(ciks, list):
            raise ValueError("invalid issuer or price category")
        if len(ciks) != len(set(ciks)) or not all(isinstance(c, str) and re.fullmatch(r"[0-9]{10}", c) for c in ciks):
            raise ValueError("invalid or repeated issuer CIK")
        if (cls in ONE and len(ciks) != 1) or (cls == "NONE" and ciks) or (cls == "MULTIPLE_ISSUERS_OBSERVED" and len(ciks) < 2):
            raise ValueError("issuer category and CIK count disagree")
        table[cls][status] += 1
        months[row["signal_date"]].append(row)
        group_by_source[source].append(row)
        sources_by_candidate[candidate].add(source)
    observed = {key: dict(sorted(value.items())) for key, value in sorted(table.items())}
    if observed != summary["table"] or len(months) != 12 or len(group_by_source) != 123:
        raise ValueError("prior summary, monthly or source-label totals differ")
    if set(x[:7] for x in months) != {f"2005-{m:02}" for m in range(1, 13)}:
        raise ValueError("expected one observed signal date per 2005 month")
    if summary.get("detail_sha256") != INPUTS[ROOT / "data/layline_insider_v430/intersection_pairs.json"]:
        raise ValueError("prior summary does not bind the detail")
    for day, group in months.items():
        per_month = defaultdict(Counter)
        for row in group:
            per_month[row["issuer_class"]][row["price_status"]] += 1
        if {k: dict(sorted(v.items())) for k, v in sorted(per_month.items())} != summary["months"].get(day):
            raise ValueError(f"monthly input mismatch: {day}")
    favorable = [row for row in rows if row["issuer_class"] == GOOD and row["price_status"] == "agree"]
    if len(favorable) != 548:
        raise ValueError("prior 548 count does not reconcile")

    issuer_cross_month_conflicts = []
    multi_candidate_labels = []
    for source, group in sorted(group_by_source.items()):
        ciks = sorted({cik for row in group for cik in row["issuer_ciks"]})
        candidates = sorted({row["candidate"] for row in group})
        if len(ciks) > 1:
            issuer_cross_month_conflicts.append({
                "source_label": source, "issuer_ciks": ciks,
                "observations": [{"signal_date": r["signal_date"], "issuer_class": r["issuer_class"],
                                  "issuer_ciks": r["issuer_ciks"]}
                                 for r in sorted(group, key=lambda x: x["signal_date"])],
            })
        if len(candidates) > 1:
            multi_candidate_labels.append({"source_label": source, "candidates": candidates})
    reused_candidates = [{"candidate": candidate, "source_labels": sorted(sources)}
                         for candidate, sources in sorted(sources_by_candidate.items()) if len(sources) > 1]
    conflicted_names = {item["source_label"] for item in issuer_cross_month_conflicts}
    selected_with_conflict = [r for r in favorable if r["source_label"] in conflicted_names]
    return {
        "status": "POST_HOC_DESCRIPTIVE_ONLY_NOT_ADMITTED",
        "all_pairs": len(rows), "all_source_labels": len(group_by_source),
        "all_candidate_labels": len(sources_by_candidate),
        "all_observed_issuer_ciks": len({c for r in rows for c in r["issuer_ciks"]}),
        "selected": {"pairs": len(favorable), "distinct_source_labels": len({r["source_label"] for r in favorable}),
                     "distinct_candidate_labels": len({r["candidate"] for r in favorable}),
                     "distinct_issuer_ciks": len({c for r in favorable for c in r["issuer_ciks"]}),
                     "posthoc_rows_on_any_cross_month_multi_cik_label": len(selected_with_conflict),
                     "posthoc_labels_on_any_cross_month_multi_cik_label": sorted({r["source_label"] for r in selected_with_conflict}),
                     "posthoc_conflicting_rows": [{"signal_date": r["signal_date"], "source_label": r["source_label"]}
                                                  for r in selected_with_conflict]},
        "months": {day: {"pairs": len(group), "source_labels": len({r["source_label"] for r in group}),
                          "selected_pairs": sum(r["issuer_class"] == GOOD and r["price_status"] == "agree" for r in group),
                          "selected_source_labels": len({r["source_label"] for r in group if r["issuer_class"] == GOOD and r["price_status"] == "agree"})}
                   for day, group in sorted(months.items())},
        "source_labels_with_multiple_issuer_ciks": issuer_cross_month_conflicts,
        "source_labels_with_multiple_candidate_strings": multi_candidate_labels,
        "candidate_strings_with_multiple_source_labels": reused_candidates,
        "limitations": ["Post-hoc selected price-available rows; not a representative population or investment signal.",
                        "CIK denotes issuer, not security, share class, vendor series or fill.",
                        "Cross-month comparisons use later information and are for retrospective quality checks only.",
                        "Source statement, historical vintage, correction-free availability, price basis, rights and execution remain unverified."],
    }


def main(output: Path):
    inputs()
    before_code, before_protocol = digest(Path(__file__).resolve()), digest(PROTOCOL)
    rows = json.loads((ROOT / "data/layline_insider_v430/intersection_pairs.json").read_text())
    summary = json.loads((ROOT / "LAYLINE_HF_CMU_INTERSECTION_RECEIPT.json").read_text())
    result = analyze(rows, summary)
    inputs()
    if digest(Path(__file__).resolve()) != before_code or digest(PROTOCOL) != before_protocol:
        raise ValueError("code or protocol changed during run")
    receipt = {"input_sha256": {str(k.relative_to(ROOT)): v for k, v in INPUTS.items()},
               "protocol_sha256": before_protocol, "code_sha256": before_code, **result}
    output.write_text(json.dumps(receipt, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    print(json.dumps({k: result[k] for k in ("all_pairs", "all_source_labels", "all_candidate_labels", "all_observed_issuer_ciks", "selected")}, indent=2))
    print(json.dumps({"source_labels_with_multiple_issuer_ciks": len(result["source_labels_with_multiple_issuer_ciks"]),
                      "source_labels_with_multiple_candidate_strings": len(result["source_labels_with_multiple_candidate_strings"]),
                      "candidate_strings_with_multiple_source_labels": len(result["candidate_strings_with_multiple_source_labels"])}))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python candidate_2005_distinct.py OUTPUT.json")
    main(Path(sys.argv[1]))
