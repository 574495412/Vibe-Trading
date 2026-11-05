"""Post-hoc same-day revision sensitivity; not a security mapping or backtest."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from research.high_quality_factors.layline_2005_issuer_audit import (
    CANDIDATES, CANDIDATE_SHA, ROOT, candidate_pairs, classify, file_hashes,
)

DATA = ROOT / "data" / "layline_insider_v430"
SOURCE = DATA / "url_sensitivity_full_receipt.json"
SOURCE_SHA = "10673fcc5ed25ea54a360259bb0ba4e463bc225ac6498cac3f2c49d02d451865"
PROTOCOL = ROOT / "LAYLINE_2005_SAME_DAY_CHANGE_PROTOCOL.md"


def same_day_only(group: dict) -> bool:
    """Allow no other uncertainty and require all source versions to agree."""
    if set(group["uncertainty_reasons"]) != {"filing_date_changed"} or not group["versions"]:
        return False
    return all(len(v["date_change_raw"]) == 8 and v["date_change_raw"].isdigit()
               and v["date_change_raw"] == v["filing_date"].replace("-", "")
               for v in group["versions"])


def group_observations(group: dict, promoted: bool) -> list[dict]:
    versions = group["versions"]
    targets = sorted({(v["ticker"], v["filing_date"], v["issuer_cik"]) for v in versions}, key=str)
    urls = sorted({v["url"] for v in versions})
    filers = sorted({v["filer_cik_raw"] for v in versions})
    reasons = [] if promoted else group["uncertainty_reasons"]
    basis = "same_day_change_posthoc" if promoted else "excluded_prior_uncertainty"
    return [{"ticker": t, "filing_date": day, "issuer_cik": cik, "accession": group["accession"],
             "uncertainty_reasons": reasons, "urls": urls, "filer_ciks": filers,
             "basis": basis} for t, day, cik in targets]


def calculate(source: dict, pairs: list[dict]) -> dict:
    if source.get("status") != "POST_HOC_ISSUER_OBSERVATIONS_ONLY_NOT_ADMITTED":
        raise ValueError("unexpected URL sensitivity status")
    accepted = list(source["accepted_observations"])
    promoted, remaining = [], []
    for group in source["uncertain_groups"]:
        if same_day_only(group):
            promoted.extend(group_observations(group, True))
        else:
            remaining.extend(group_observations(group, False))
    prior = {(p["signal_date"], p["source_label"], p["candidate"]): p for p in source["pairs"]}
    if len(prior) != 713 or len(pairs) != 713:
        raise ValueError("fixed prior candidate pairs missing or duplicated")
    detailed = classify(pairs, accepted + promoted + remaining)
    transitions = Counter()
    changed = []
    for p in detailed:
        key = (p["signal_date"], p["source_label"], p["candidate"])
        before = prior[key]["category"]
        transitions[f"{before} -> {p['category']}"] += 1
        if before != p["category"]:
            changed.append({"signal_date": p["signal_date"], "source_label": p["source_label"],
                            "candidate": p["candidate"], "before": before, "after": p["category"],
                            "before_ciks": prior[key]["issuer_ciks"], "after_ciks": p["issuer_ciks"]})
    by_category = {}
    for category in ("NONE", "ONE_ISSUER_OBSERVED", "MULTIPLE_ISSUERS_OBSERVED"):
        rows = [p for p in detailed if p["category"] == category]
        by_category[category] = {"pairs": len(rows), "distinct_source_labels": len({p["source_label"] for p in rows}),
                                 "distinct_candidate_tickers": len({p["candidate"] for p in rows}),
                                 "pairs_with_uncertainty": sum(p["unique_uncertain_filings"] > 0 for p in rows)}
    monthly = {}
    for day in sorted({p["signal_date"] for p in detailed}):
        rows = [p for p in detailed if p["signal_date"] == day]
        monthly[day] = {"pairs": len(rows), "categories": dict(sorted(Counter(p["category"] for p in rows).items())),
                        "pairs_with_uncertainty": sum(p["unique_uncertain_filings"] > 0 for p in rows)}
    return {"status": "POST_HOC_SAME_DAY_CHANGE_ISSUER_OBSERVATIONS_NOT_ADMITTED",
            "source_counts": {"prior_accepted_observations": len(accepted),
                              "added_same_day_change_observations": len(promoted),
                              "remaining_uncertain_observations": len(remaining)},
            "by_category": by_category, "monthly": monthly,
            "category_transitions": dict(sorted(transitions.items())), "changed_pairs": changed,
            "pairs": detailed, "added_same_day_change_observations": promoted,
            "limitations": ["Post-hoc sensitivity; strict primary and URL sensitivity results remain unchanged.",
                            "Equal filing/change dates do not prove that no correction occurred or historical real-time availability.",
                            "Issuer/ticker observation does not prove security identity, price source or fill."]}


def main(full_output: Path, compact_output: Path) -> None:
    if file_hashes(SOURCE)[0] != SOURCE_SHA or file_hashes(CANDIDATES)[0] != CANDIDATE_SHA:
        raise ValueError("fixed source receipt hash mismatch")
    protocol_hash, code_hash = file_hashes(PROTOCOL)[0], file_hashes(Path(__file__))[0]
    source = json.loads(SOURCE.read_text())
    result = calculate(source, candidate_pairs(json.loads(CANDIDATES.read_text())))
    result.update({"source_full_receipt_sha256": SOURCE_SHA, "candidate_receipt_sha256": CANDIDATE_SHA,
                   "protocol_sha256": protocol_hash, "code_sha256": code_hash})
    if (file_hashes(SOURCE)[0] != SOURCE_SHA or file_hashes(CANDIDATES)[0] != CANDIDATE_SHA
            or file_hashes(PROTOCOL)[0] != protocol_hash or file_hashes(Path(__file__))[0] != code_hash):
        raise ValueError("source or code changed during calculation")
    raw = (json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()
    full_output.write_bytes(raw)
    compact = {k: v for k, v in result.items() if k != "added_same_day_change_observations"}
    compact["full_receipt"] = {"sha256": file_hashes(full_output)[0], "bytes": len(raw),
                               "location": "data/layline_insider_v430/same_day_sensitivity_full_receipt.json",
                               "note": "Source receipt retains all URL/filer variants and all excluded groups."}
    compact_output.write_text(json.dumps(compact, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    print(json.dumps({"source_counts": result["source_counts"], "by_category": result["by_category"],
                      "category_transitions": result["category_transitions"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full_output", type=Path)
    parser.add_argument("compact_output", type=Path)
    args = parser.parse_args()
    main(args.full_output, args.compact_output)
