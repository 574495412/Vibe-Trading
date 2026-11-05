"""Bounded issuer observations from Layline filings; not a security crosswalk."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "layline_insider_v430"
ZIP = DATA / "lit_submission.zip"
META = DATA / "metadata.json"
CANDIDATES = ROOT / "HF_2005_LABEL_DIAGNOSTIC_RECEIPT.json"
PROTOCOL = ROOT / "LAYLINE_2005_ISSUER_PROTOCOL.md"
SOURCE_SIZE = 887_601_633
SOURCE_MD5 = "79045477a390a95cc5b5749f5a82df59"
META_SHA = "012970e98a890987d51eaac31ca9842b97cba956e467a005ecb1c251e333210f"
CANDIDATE_SHA = "4c35bd0492287abb0d37b6a4b08c193a86a0c65f649ddd05f2fd5350aa58e35b"
FIELDS = ("URL", "acceptanceDatetime", "accessionNumber", "filingDate",
          "dateOfFilingDateChange", "issuerCIK", "issuerCik", "issuerName",
          "issuerTradingSymbol")
ACCESSION = re.compile(r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
CIK = re.compile(r"^[0-9]{1,10}$")


def file_hashes(path: Path) -> tuple[str, str, int]:
    sha = hashlib.sha256()
    md5 = hashlib.md5()  # Publisher-supplied legacy checksum; SHA-256 also recorded.
    size = 0
    with path.open("rb") as src:
        for block in iter(lambda: src.read(8 * 1024 * 1024), b""):
            size += len(block)
            sha.update(block)
            md5.update(block)
    return sha.hexdigest(), md5.hexdigest(), size


def ticker_normalize(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1].strip()
    return value


def candidate_pairs(receipt: dict) -> list[dict]:
    pairs = []
    for item in receipt["pairs"]:
        for variant in item["candidate_text_variants"]:
            if (variant["open_positive_unique"] and not variant["matches_other_active_label"]
                    and not variant["shared_by_active_labels"]):
                pairs.append({"signal_date": item["signal_date"],
                              "source_label": item["ticker"], "candidate": variant["candidate"]})
    keys = [(p["signal_date"], p["source_label"]) for p in pairs]
    if len(pairs) != 713 or len(set(keys)) != 713:
        raise ValueError("fixed 713 prior candidate pairs missing or duplicated")
    return pairs


def inspect_row(row: dict) -> tuple[dict | None, tuple[str, ...]]:
    """Validate one candidate-symbol row. Invalid reasons are retained, not repaired."""
    reasons = []
    ticker = ticker_normalize(row["issuerTradingSymbol"])
    accession = row["accessionNumber"].strip()
    xml_cik = row["issuerCik"].strip()
    header_cik = row["issuerCIK"].strip()
    if not ACCESSION.fullmatch(accession):
        reasons.append("invalid_accession")
    if not CIK.fullmatch(xml_cik):
        reasons.append("invalid_xml_issuer_cik")
        normalized = None
    else:
        normalized = xml_cik.zfill(10)
    if header_cik:
        if not CIK.fullmatch(header_cik):
            reasons.append("invalid_header_issuer_cik")
        elif normalized is not None and header_cik.zfill(10) != normalized:
            reasons.append("issuer_cik_conflict")
    raw_date = row["filingDate"].strip()
    filing = pd.to_datetime(raw_date, format="%Y%m%d", errors="coerce") if re.fullmatch(r"[0-9]{8}", raw_date) else pd.NaT
    if pd.isna(filing):
        reasons.append("invalid_filing_date")
    acceptance = row["acceptanceDatetime"].strip()
    at = (pd.to_datetime(acceptance, format="%Y%m%d%H%M%S", errors="coerce")
          if re.fullmatch(r"[0-9]{14}", acceptance) else pd.NaT)
    if pd.isna(at):
        reasons.append("invalid_acceptance_datetime")
    elif not pd.isna(filing) and at.date() != filing.date():
        reasons.append("acceptance_filing_date_disagreement")
    if row["dateOfFilingDateChange"].strip():
        reasons.append("filing_date_changed")
    # These timestamps are source claims, not proof of historical availability.
    parsed = None if pd.isna(filing) else {
        "ticker": ticker, "filing_date": filing.date().isoformat(), "accession": accession,
        "issuer_cik": normalized, "issuer_name": row["issuerName"].strip(),
        "url": row["URL"].strip(), "acceptance_raw": acceptance,
    }
    return parsed, tuple(reasons)


def classify(pairs: list[dict], observations: list[dict]) -> list[dict]:
    """Separate accepted issuer CIKs from uncertain pre-signal source rows."""
    by_ticker = {}
    for obs in observations:
        by_ticker.setdefault(obs["ticker"], []).append(obs)
    output = []
    for pair in pairs:
        signal = pd.Timestamp(pair["signal_date"])
        start = signal - pd.DateOffset(months=12)
        rows = [o for o in by_ticker.get(pair["candidate"], [])
                if start <= pd.Timestamp(o["filing_date"]) < signal]
        valid = [o for o in rows if not o["uncertainty_reasons"]]
        uncertain = [o for o in rows if o["uncertainty_reasons"]]
        ciks = sorted({o["issuer_cik"] for o in valid})
        category = ("NONE" if not ciks else
                    "ONE_ISSUER_OBSERVED" if len(ciks) == 1 else "MULTIPLE_ISSUERS_OBSERVED")
        examples = sorted(valid, key=lambda o: (o["filing_date"], o["accession"]), reverse=True)[:5]
        output.append({**pair, "window_start": start.date().isoformat(), "category": category,
                       "issuer_ciks": ciks, "unique_accepted_filings": len(valid),
                       "unique_uncertain_filings": len(uncertain),
                       "uncertainty_reasons": dict(sorted(Counter(
                           reason for o in uncertain for reason in o["uncertainty_reasons"]).items())),
                       "latest_filing_date": max((o["filing_date"] for o in valid), default=None),
                       "filing_examples": examples})
    return output


def main(output: Path) -> None:
    meta_hash = file_hashes(META)[0]
    candidate_hash = file_hashes(CANDIDATES)[0]
    if meta_hash != META_SHA or candidate_hash != CANDIDATE_SHA:
        raise ValueError("fixed metadata or candidate receipt hash mismatch")
    metadata = json.loads(META.read_text())["data"]
    file_entries = [x for x in metadata["files"] if x["dataFile"]["id"] == 13148285]
    if (metadata["versionNumber"], metadata["versionMinorNumber"]) != (430, 0) or len(file_entries) != 1:
        raise ValueError("unexpected Dataverse version/file metadata")
    details = file_entries[0]
    if (details.get("restricted") is not False or details["dataFile"]["filesize"] != SOURCE_SIZE
            or details["dataFile"]["checksum"]["value"] != SOURCE_MD5
            or metadata.get("license", {}).get("name") != "CC BY 4.0"):
        raise ValueError("unexpected source license, length or published checksum")
    source_sha, source_md5, source_size = file_hashes(ZIP)
    if source_size != SOURCE_SIZE or source_md5 != SOURCE_MD5:
        raise ValueError("downloaded ZIP does not match publisher checksum")
    before_code, before_protocol = file_hashes(Path(__file__))[0], file_hashes(PROTOCOL)[0]
    pairs = candidate_pairs(json.loads(CANDIDATES.read_text()))
    tickers = {p["candidate"] for p in pairs}
    source_counts = Counter()
    unique = {}
    duplicate_signatures = {}
    with zipfile.ZipFile(ZIP) as archive:
        if "lit_submission.csv" not in archive.namelist():
            raise ValueError("missing expected source table")
        with archive.open("lit_submission.csv") as src:
            for chunk in pd.read_csv(src, usecols=list(FIELDS), dtype="string", keep_default_na=False,
                                     na_filter=False, chunksize=100_000, low_memory=False):
                source_counts["all_source_rows"] += len(chunk)
                # Eligible lookbacks are entirely in 2004–2005. Also keep
                # malformed dates for candidate-symbol source diagnostics.
                dates = chunk["filingDate"].str.strip()
                plausible = dates.str[:4].isin(["2004", "2005"]) | ~dates.str.fullmatch(r"[0-9]{8}")
                narrowed = chunk.loc[plausible]
                symbols = narrowed["issuerTradingSymbol"].map(ticker_normalize)
                selected = narrowed.loc[symbols.isin(tickers)]
                source_counts["candidate_symbol_rows_in_scope_or_invalid_date"] += len(selected)
                for row in selected.to_dict("records"):
                    parsed, reasons = inspect_row(row)
                    if parsed is None:
                        source_counts["candidate_rows_invalid_filing_date"] += 1
                        continue
                    if not ("2004-01-01" <= parsed["filing_date"] <= "2005-12-30"):
                        continue
                    source_counts["candidate_rows_2004_2005"] += 1
                    for reason in reasons:
                        source_counts[f"candidate_rows_{reason}"] += 1
                    changed = row["dateOfFilingDateChange"].strip()
                    if changed:
                        if not re.fullmatch(r"[0-9]{8}", changed):
                            source_counts["candidate_rows_change_date_invalid"] += 1
                        elif changed == row["filingDate"].strip():
                            source_counts["candidate_rows_change_date_same_as_filing"] += 1
                        else:
                            source_counts["candidate_rows_change_date_other_than_filing"] += 1
                    parsed["uncertainty_reasons"] = list(reasons)
                    # Multiple reporting owners can yield repeated accessions.
                    # Distinct metadata for the same group are not resolved by
                    # selecting the first; exclude the whole conflicting group.
                    if ACCESSION.fullmatch(parsed["accession"]):
                        key = (parsed["ticker"], parsed["filing_date"], parsed["accession"], parsed["issuer_cik"])
                    else:
                        key = (parsed["ticker"], parsed["filing_date"], parsed["accession"],
                               parsed["issuer_cik"], source_counts["candidate_rows_2004_2005"])
                    signature = json.dumps(parsed, sort_keys=True, ensure_ascii=True)
                    if key in unique:
                        source_counts["duplicate_source_rows"] += 1
                        duplicate_signatures[key].add(signature)
                    else:
                        unique[key] = parsed
                        duplicate_signatures[key] = {signature}
    conflicts = []
    for key, signatures in unique.items():
        versions = duplicate_signatures[key]
        if len(versions) > 1:
            old = set(signatures["uncertainty_reasons"])
            for version in versions:
                old.update(json.loads(version)["uncertainty_reasons"])
            old.add("duplicate_metadata_conflict")
            signatures["uncertainty_reasons"] = sorted(old)
            conflicts.append({"ticker": key[0], "filing_date": key[1], "accession": key[2],
                              "issuer_cik": key[3], "versions": [json.loads(v) for v in sorted(versions)]})
    source_counts["unique_candidate_filings_2004_2005"] = len(unique)
    source_counts["duplicate_metadata_conflict_groups"] = len(conflicts)
    detailed = classify(pairs, list(unique.values()))
    totals = Counter(p["category"] for p in detailed)
    monthly = {}
    for day in sorted({p["signal_date"] for p in detailed}):
        rows = [p for p in detailed if p["signal_date"] == day]
        monthly[day] = {"pairs": len(rows), "categories": dict(sorted(Counter(p["category"] for p in rows).items())),
                        "pairs_with_uncertainty": sum(p["unique_uncertain_filings"] > 0 for p in rows)}
    by_category = {}
    for category in ("NONE", "ONE_ISSUER_OBSERVED", "MULTIPLE_ISSUERS_OBSERVED"):
        rows = [p for p in detailed if p["category"] == category]
        by_category[category] = {"pairs": len(rows), "distinct_source_labels": len({p["source_label"] for p in rows}),
                                 "distinct_candidate_tickers": len({p["candidate"] for p in rows}),
                                 "pairs_with_uncertainty": sum(p["unique_uncertain_filings"] > 0 for p in rows)}
    if (file_hashes(ZIP) != (source_sha, source_md5, source_size)
            or file_hashes(META)[0] != meta_hash or file_hashes(CANDIDATES)[0] != candidate_hash
            or file_hashes(PROTOCOL)[0] != before_protocol or file_hashes(Path(__file__))[0] != before_code):
        raise ValueError("source or code changed during scan")
    receipt = {"status": "ISSUER_OBSERVATIONS_ONLY_NOT_ADMITTED", "source_doi": "10.7910/DVN/VH6GVH",
               "source_version": "430.0", "source_file_id": 13148285, "source_size": source_size,
               "source_sha256": source_sha, "source_published_md5": source_md5,
               "metadata_sha256": meta_hash, "candidate_receipt_sha256": candidate_hash,
               "protocol_sha256": before_protocol, "code_sha256": before_code,
               "runtime": {"python": platform.python_version(), "pandas": pd.__version__},
               "source_counts": dict(sorted(source_counts.items())), "category_counts": dict(sorted(totals.items())),
               "by_category": by_category, "monthly": monthly, "pairs": detailed,
               "duplicate_metadata_conflicts": conflicts,
               "limitations": ["Issuer observation is not a security identity, vendor mapping, or verified fill.",
                               "The 2026 snapshot and timestamps are not proof of a 2005 live data vintage.",
                               "Filtered candidate sample is post-hoc and not an investable selection."]}
    output.write_text(json.dumps(receipt, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    print(json.dumps({"source_counts": receipt["source_counts"], "by_category": by_category}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
