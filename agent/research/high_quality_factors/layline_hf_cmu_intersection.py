"""Post-hoc source classifications, not a factor or account outcome."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from research.high_quality_factors.layline_2005_issuer_audit import ROOT, file_hashes

ISSUER = ROOT / "LAYLINE_2005_SAME_DAY_CHANGE_RECEIPT.json"
PRICE = ROOT / "HF_CMU_CANDIDATE_RECEIPT.json"
DETAIL = ROOT / "data" / "hf_cmu_candidate" / "pairs.json"
PROTOCOL = ROOT / "LAYLINE_HF_CMU_INTERSECTION_PROTOCOL.md"
EXPECTED = {
    "issuer": "b72b32c183a507ca3d53ff662d914a58121117d6cab30820b6da725ad2b86c3c",
    "price": "138dfc1ea09f10e9ee4812d082472dc4997b825984afd0528a347b689b9f1156",
    "detail": "0f0bce846d18765c553dc4341004cd1c604ea18ffc69623ba7c34cb41303414b",
}


def key(row):
    return row["signal_date"], row["source_label"], row["candidate"]


def issuer_class(row):
    category = row["category"]
    if category == "ONE_ISSUER_OBSERVED":
        if not isinstance(row["unique_uncertain_filings"], int) or row["unique_uncertain_filings"] < 0:
            raise ValueError("invalid issuer uncertainty count")
        return ("one_with_excluded_rows_under_relaxed_rule" if row["unique_uncertain_filings"]
                else "one_no_excluded_rows_under_relaxed_rule")
    if category in {"NONE", "MULTIPLE_ISSUERS_OBSERVED"}:
        return category
    raise ValueError("unexpected issuer category")


def join(issuer: dict, prices: dict, detail: list[dict], *, expected_pairs=713):
    if (issuer.get("status") != "POST_HOC_SAME_DAY_CHANGE_ISSUER_OBSERVATIONS_NOT_ADMITTED"
            or prices.get("status") != "NOT_ADMITTED"):
        raise ValueError("unexpected evidence status")
    irows = issuer["pairs"]
    if len(irows) != expected_pairs or len(detail) != expected_pairs:
        raise ValueError("unexpected candidate count")
    imap = {key(row): row for row in irows}
    pmap = {key(row): row for row in detail}
    if len(imap) != expected_pairs or len(pmap) != expected_pairs or set(imap) != set(pmap):
        raise ValueError("candidate keys duplicated or unmatched")
    pmarg = Counter(p["status"] for p in detail)
    expected_marg = {name: count for name, count in prices["overall"].items()
                     if name != "candidate_pairs" and count != 0}
    if prices["overall"]["candidate_pairs"] != expected_pairs or dict(pmarg) != expected_marg:
        raise ValueError("price marginal does not reconcile")
    imarg = Counter(p["category"] for p in irows)
    if any(imarg[category] != data["pairs"] for category, data in issuer["by_category"].items()):
        raise ValueError("issuer marginal does not reconcile")
    rows = []
    for k in sorted(imap):
        ir, pr = imap[k], pmap[k]
        rows.append({"signal_date": k[0], "source_label": k[1], "candidate": k[2],
                     "next_session": pr["next_session"], "issuer_category": ir["category"],
                     "issuer_class": issuer_class(ir), "issuer_ciks": ir["issuer_ciks"],
                     "issuer_uncertain_filings": ir["unique_uncertain_filings"],
                     "price_status": pr["status"]})
    table, months = defaultdict(Counter), defaultdict(lambda: defaultdict(Counter))
    for row in rows:
        table[row["issuer_class"]][row["price_status"]] += 1
        months[row["signal_date"]][row["issuer_class"]][row["price_status"]] += 1
    table_out = {k: dict(sorted(v.items())) for k, v in sorted(table.items())}
    month_out = {day: {k: dict(sorted(v.items())) for k, v in sorted(classes.items())}
                 for day, classes in sorted(months.items())}
    if sum(sum(v.values()) for v in table.values()) != expected_pairs:
        raise ValueError("intersection does not reconcile")
    return {"table": table_out, "months": month_out, "pairs": rows,
            "issuer_marginal": dict(sorted(imarg.items())), "price_marginal": dict(sorted(pmarg.items()))}


def main(detail_output: Path, summary_output: Path):
    inputs = {"issuer": ISSUER, "price": PRICE, "detail": DETAIL}
    if {k: file_hashes(v)[0] for k, v in inputs.items()} != EXPECTED:
        raise ValueError("fixed source hash mismatch")
    code_hash, protocol_hash = file_hashes(Path(__file__))[0], file_hashes(PROTOCOL)[0]
    issuer = json.loads(ISSUER.read_text()); prices = json.loads(PRICE.read_text())
    if prices.get("detail_sha256") != EXPECTED["detail"]:
        raise ValueError("price summary does not bind detail")
    result = join(issuer, prices, json.loads(DETAIL.read_text()))
    if ({k: file_hashes(v)[0] for k, v in inputs.items()} != EXPECTED
            or file_hashes(Path(__file__))[0] != code_hash or file_hashes(PROTOCOL)[0] != protocol_hash):
        raise ValueError("input or code changed")
    raw = (json.dumps(result["pairs"], indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()
    detail_output.write_bytes(raw)
    output = {"status": "POST_HOC_CLASSIFICATION_NOT_ADMITTED", "source_sha256": EXPECTED,
              "protocol_sha256": protocol_hash, "code_sha256": code_hash,
              "detail_sha256": file_hashes(detail_output)[0], "pairs": len(result["pairs"]),
              "table": result["table"], "months": result["months"],
              "issuer_marginal": result["issuer_marginal"], "price_marginal": result["price_marginal"],
              "limitations": ["Post-hoc source classifications, not security identity or a trading universe.",
                              "Issuer date changes and source revisions remain unresolved.",
                              "Similar opens do not prove fills, adjustment equivalence, or independence."]}
    summary_output.write_text(json.dumps(output, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    print(json.dumps(output["table"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("detail_output", type=Path)
    parser.add_argument("summary_output", type=Path)
    args = parser.parse_args()
    main(args.detail_output, args.summary_output)
