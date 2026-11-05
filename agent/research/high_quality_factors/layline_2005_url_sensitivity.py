"""Post-hoc accession URL sensitivity; never a security/price mapping."""
from __future__ import annotations

import argparse
import json
import platform
import re
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

from research.high_quality_factors.layline_2005_issuer_audit import (
    ACCESSION, CANDIDATES, CANDIDATE_SHA, CIK, DATA, FIELDS, META, META_SHA,
    SOURCE_MD5, SOURCE_SIZE, ZIP, candidate_pairs, classify, file_hashes, inspect_row,
    ticker_normalize,
)

ROOT = Path(__file__).resolve().parent
PROTOCOL = ROOT / "LAYLINE_2005_URL_SENSITIVITY_PROTOCOL.md"
PRIMARY = DATA / "primary_full_receipt.json"
PRIMARY_SHA = "be3b07d9f6cb08c47a3b23a0d789e0efb0ff2a48a3e9af74b1c00d3f2b976502"
PATH_PATTERN = re.compile(r"^/Archives/edgar/data/([0-9]+)/([0-9]{18})/?$")


def archive_check(url: str, filer_cik: str, accession: str) -> tuple[str, ...]:
    """Require every archive URL to be tied to its actual filer and accession."""
    try:
        p = urlparse(url.strip())
        port = p.port
    except ValueError:
        return ("invalid_archive_url",)
    path = PATH_PATTERN.fullmatch(p.path)
    reasons = []
    if (p.scheme != "https" or p.hostname not in {"www.sec.gov", "sec.gov"}
            or p.username or p.password or port or p.query or p.fragment or path is None):
        reasons.append("invalid_archive_url")
    if not CIK.fullmatch(filer_cik.strip()):
        reasons.append("invalid_filer_cik")
    if path is not None:
        if not ACCESSION.fullmatch(accession) or path.group(2) != accession.replace("-", ""):
            reasons.append("url_accession_mismatch")
        if CIK.fullmatch(filer_cik.strip()) and int(path.group(1)) != int(filer_cik.strip()):
            reasons.append("url_filer_mismatch")
    return tuple(reasons)


def make_group(key: str, rows: list[dict]) -> tuple[list[dict], dict | None]:
    """Conservatively classify every version of one filing accession."""
    signatures = set()
    reasons = set()
    audit_versions = []
    for raw in rows:
        parsed, primary_reasons = inspect_row(raw)
        if parsed is None:
            raise ValueError("make_group requires a valid in-scope filing date")
        header = raw["issuerCIK"].strip()
        normalized_header = header.zfill(10) if CIK.fullmatch(header) else header
        change = raw["dateOfFilingDateChange"].strip()
        sig = (parsed["ticker"], parsed["filing_date"], parsed["acceptance_raw"],
               change, parsed["issuer_cik"], normalized_header, parsed["issuer_name"])
        signatures.add(sig)
        reasons.update(primary_reasons)
        filer = raw["filerCik"].strip()
        reasons.update(archive_check(parsed["url"], filer, parsed["accession"]))
        audit_versions.append({"ticker": parsed["ticker"], "filing_date": parsed["filing_date"],
                               "issuer_cik": parsed["issuer_cik"], "header_cik_raw": header,
                               "issuer_name": parsed["issuer_name"], "acceptance_raw": parsed["acceptance_raw"],
                               "date_change_raw": change, "filer_cik_raw": filer,
                               "url": parsed["url"], "primary_reasons": list(primary_reasons)})
    if len(signatures) != 1:
        reasons.add("material_metadata_conflict")
    # At least one observation for each ticker/date in a conflicted group;
    # every such observation remains uncertain, never a chosen winning row.
    targets = sorted({(v["ticker"], v["filing_date"], v["issuer_cik"]) for v in audit_versions}, key=str)
    unique_versions = {json.dumps(v, sort_keys=True, ensure_ascii=True) for v in audit_versions}
    urls = sorted({v["url"] for v in audit_versions})
    filers = sorted({v["filer_cik_raw"] for v in audit_versions})
    obs = [{"ticker": t, "filing_date": day, "issuer_cik": cik, "accession": key,
            "uncertainty_reasons": sorted(reasons), "urls": urls, "filer_ciks": filers}
           for t, day, cik in targets]
    conflict = ({"accession": key, "uncertainty_reasons": sorted(reasons),
                 "versions": [json.loads(v) for v in sorted(unique_versions)]}
                if reasons else None)
    return obs, conflict


def main(full_output: Path, compact_output: Path) -> None:
    source = file_hashes(ZIP)
    if (source[1:] != (SOURCE_MD5, SOURCE_SIZE) or file_hashes(META)[0] != META_SHA
            or file_hashes(CANDIDATES)[0] != CANDIDATE_SHA or file_hashes(PRIMARY)[0] != PRIMARY_SHA):
        raise ValueError("fixed inputs do not match")
    code_hash, protocol_hash = file_hashes(Path(__file__))[0], file_hashes(PROTOCOL)[0]
    primary_code_hash = file_hashes(ROOT / "layline_2005_issuer_audit.py")[0]
    pairs = candidate_pairs(json.loads(CANDIDATES.read_text()))
    tickers = {p["candidate"] for p in pairs}
    groups: dict[str, list[dict]] = {}
    counts = Counter()
    with zipfile.ZipFile(ZIP) as archive:
        with archive.open("lit_submission.csv") as src:
            for chunk in pd.read_csv(src, usecols=list(FIELDS) + ["filerCik"], dtype="string",
                                     keep_default_na=False, na_filter=False, chunksize=100_000, low_memory=False):
                counts["all_source_rows"] += len(chunk)
                dates = chunk["filingDate"].str.strip()
                possible = dates.str[:4].isin(["2004", "2005"]) | ~dates.str.fullmatch(r"[0-9]{8}")
                narrowed = chunk.loc[possible]
                selected = narrowed.loc[narrowed["issuerTradingSymbol"].map(ticker_normalize).isin(tickers)]
                for row in selected.to_dict("records"):
                    parsed, _ = inspect_row(row)
                    if parsed is None:
                        counts["candidate_rows_invalid_filing_date"] += 1
                        continue
                    if not ("2004-01-01" <= parsed["filing_date"] <= "2005-12-30"):
                        continue
                    counts["candidate_rows_2004_2005"] += 1
                    accession = row["accessionNumber"].strip()
                    if not ACCESSION.fullmatch(accession):
                        accession = f"INVALID_{counts['candidate_rows_2004_2005']}"
                    groups.setdefault(accession, []).append(row)
    observations, conflicts = [], []
    for accession, rows in groups.items():
        result, conflict = make_group(accession, rows)
        observations.extend(result)
        if conflict is not None:
            conflicts.append(conflict)
    counts["accession_groups"] = len(groups)
    counts["uncertain_accession_groups"] = len(conflicts)
    for conflict in conflicts:
        for reason in conflict["uncertainty_reasons"]:
            counts[f"groups_{reason}"] += 1
    detailed = classify(pairs, observations)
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
    if (file_hashes(ZIP) != source or file_hashes(META)[0] != META_SHA
            or file_hashes(CANDIDATES)[0] != CANDIDATE_SHA or file_hashes(PRIMARY)[0] != PRIMARY_SHA
            or file_hashes(PROTOCOL)[0] != protocol_hash or file_hashes(Path(__file__))[0] != code_hash
            or file_hashes(ROOT / "layline_2005_issuer_audit.py")[0] != primary_code_hash):
        raise ValueError("source, protocol or code changed during scan")
    details = {"status": "POST_HOC_ISSUER_OBSERVATIONS_ONLY_NOT_ADMITTED", "source_sha256": source[0],
               "source_md5": source[1], "source_size": source[2], "primary_receipt_sha256": PRIMARY_SHA,
               "candidate_receipt_sha256": CANDIDATE_SHA, "protocol_sha256": protocol_hash,
               "code_sha256": code_hash, "primary_code_sha256": primary_code_hash,
               "runtime": {"python": platform.python_version(), "pandas": pd.__version__},
               "source_counts": dict(sorted(counts.items())), "by_category": by_category,
               "monthly": monthly, "pairs": detailed, "uncertain_groups": conflicts,
               # Full accepted observations retain every distinct source URL/filer.
               "accepted_observations": [o for o in observations if not o["uncertainty_reasons"]],
               "limitations": ["Post-hoc sensitivity; the primary result remains unchanged.",
                               "Filing issuer/ticker does not prove security or source-bar identity.",
                               "Current source version is not proof of a historical live vintage.",
                               "Only candidate-ticker rows were examined; cross-ticker groups outside this set are unchecked."]}
    raw = (json.dumps(details, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()
    full_output.write_bytes(raw)
    compact = {k: v for k, v in details.items() if k not in {"uncertain_groups", "accepted_observations"}}
    compact["full_receipt"] = {"sha256": file_hashes(full_output)[0], "bytes": len(raw),
                               "location": "data/layline_insider_v430/url_sensitivity_full_receipt.json",
                               "uncertain_group_count": len(conflicts),
                               "accepted_observation_count": len(details["accepted_observations"])}
    compact_output.write_text(json.dumps(compact, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    print(json.dumps({"source_counts": details["source_counts"], "by_category": by_category}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full_output", type=Path)
    parser.add_argument("compact_output", type=Path)
    args = parser.parse_args()
    main(args.full_output, args.compact_output)
