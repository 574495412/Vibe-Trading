"""Inspect one Varve sample ZIP as unadmitted, date-only split leads.

The vendor's issuer ID is not a security ID.  This module intentionally has
no conversion to CorporateAction and invents no announcement timestamp,
source vintage, execution date, or payment availability.  Counts are suitable
for a local diagnostic; source bytes and row-level data remain subject to the
source's license.  A checksum is an integrity check, not source authentication.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

SPLIT_MEMBER = "varve_corporate_actions_splits_sample.csv"
SAMPLE_SHA256 = "492bf906592002cd0a642056acd83ebcacd96ba19ec90315f9c54ce71c6f2aeb"
_REQUIRED = {"cik", "varve_id", "company", "ticker", "type", "ratio", "factor", "announced",
             "record_date", "payable_date", "effective_date", "ex_date", "ex_date_source",
             "confidence", "announce_accession", "first_restating_accession"}
_ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}\Z")
_RATIO = re.compile(r"([1-9]\d*)-for-([1-9]\d*)\Z")


@dataclass(frozen=True)
class SplitLead:
    """Supplier claims, not a security-level or executable action record."""

    row_number: int  # Logical CSV data row, starting at 2
    cik: str
    provider_company_id: str
    ticker_label: str
    kind: str
    ratio: str
    vendor_factor: Decimal
    announced_date: date | None
    record_date: date | None
    payable_date: date | None
    effective_date: date | None
    ex_date: date | None
    ex_date_source: str
    confidence: str
    announce_accession: str | None
    first_restating_accession: str | None
    # No plausible timestamp or ticker may be promoted into these fields.
    permanent_security_id: None = None
    known_at: None = None
    account_available_at: None = None


def _date(value: str) -> date | None:
    if not value:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("invalid date in split sample") from exc
    if parsed.isoformat() != value:
        raise ValueError("split sample dates must be ISO calendar dates")
    return parsed


def _accession(value: str) -> str | None:
    if value and not _ACCESSION.fullmatch(value):
        raise ValueError("invalid SEC accession")
    return value or None


def _lead(row: dict[str, str], row_number: int) -> SplitLead:
    if None in row or any(value is None for value in row.values()):
        raise ValueError("malformed split CSV row")
    cik, company_id, ticker = row["cik"], row["varve_id"], row["ticker"]
    if not re.fullmatch(r"\d{1,10}", cik) or int(cik) == 0 or not company_id or not ticker:
        raise ValueError("missing issuer or ticker label")
    kind, ratio = row["type"], row["ratio"]
    match = _RATIO.fullmatch(ratio)
    if kind not in {"forward_split", "reverse_split"} or match is None:
        raise ValueError("unsupported split type or ratio")
    numerator, denominator = map(int, match.groups())
    if (kind == "forward_split" and numerator <= denominator) or (kind == "reverse_split" and numerator >= denominator):
        raise ValueError("split type and ratio disagree")
    try:
        factor = Decimal(row["factor"])
    except InvalidOperation as exc:
        raise ValueError("invalid split factor") from exc
    if not factor.is_finite() or factor <= 0:
        raise ValueError("invalid split factor")
    # Permit vendor decimal rounding without reversing the factor convention.
    expected = Fraction(numerator, denominator)
    observed = Fraction(factor)
    if abs(observed - expected) > expected * Fraction(1, 10**10):
        raise ValueError("split ratio and factor disagree")
    return SplitLead(row_number, cik, company_id, ticker, kind, ratio, factor,
                     _date(row["announced"]), _date(row["record_date"]), _date(row["payable_date"]),
                     _date(row["effective_date"]), _date(row["ex_date"]), row["ex_date_source"],
                     row["confidence"], _accession(row["announce_accession"]),
                     _accession(row["first_restating_accession"]))


def inspect_split_sample(path: str | Path, expected_sha256: str = SAMPLE_SHA256):
    """Return (local leads, aggregate receipt) for an explicitly pinned ZIP.

    All members are CRC checked from one in-memory byte snapshot; there is no
    extraction. The caller must establish data rights before retaining or
    publishing records. The supplied hash is not evidence of vendor origin.
    """
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected SHA-256 must be 64 lowercase hexadecimal characters")
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("source must be a regular, non-symlink file")
    raw = source.read_bytes()
    if len(raw) > 10_000_000 or sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("sample ZIP exceeds limit or SHA-256 does not match")
    try:
        with ZipFile(BytesIO(raw)) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if (len(infos) > 100 or len(names) != len(set(names)) or SPLIT_MEMBER not in names
                    or sum(info.file_size for info in infos) > 25_000_000):
                raise ValueError("invalid sample ZIP members or decompressed size")
            if archive.testzip() is not None:
                raise ValueError("sample ZIP CRC mismatch")
            with archive.open(SPLIT_MEMBER) as item:
                reader = csv.DictReader(TextIOWrapper(item, encoding="utf-8-sig", newline=""))
                if reader.fieldnames is None or len(reader.fieldnames) != len(set(reader.fieldnames)) or not _REQUIRED <= set(reader.fieldnames):
                    raise ValueError("missing or duplicated split CSV columns")
                leads = tuple(_lead(row, line) for line, row in enumerate(reader, start=2))
    except (BadZipFile, UnicodeError, csv.Error) as exc:
        raise ValueError("invalid sample ZIP or CSV") from exc
    counts: dict[str, int] = {}
    for lead in leads:
        counts[lead.ex_date_source or "unspecified"] = counts.get(lead.ex_date_source or "unspecified", 0) + 1
    groups: dict[tuple[str, date], int] = {}
    for lead in leads:
        if lead.ex_date is not None:
            key = (lead.provider_company_id, lead.ex_date)
            groups[key] = groups.get(key, 0) + 1
    receipt = {
        "status": "NOT_ADMITTED",
        "source_sha256": expected_sha256,
        "source_size_bytes": len(raw),
        "zip_members": len(infos),
        "split_rows": len(leads),
        "company_ids": len({lead.provider_company_id for lead in leads}),
        "ex_dates_2004_2025": sum(lead.ex_date is not None and 2004 <= lead.ex_date.year <= 2025 for lead in leads),
        "ex_date_sources": counts,
        "company_date_duplicates": sum(count > 1 for count in groups.values()),
        "known_at": "UNKNOWN", "security_identity": "UNKNOWN", "payment_availability": "UNKNOWN",
        "source_completeness": "UNKNOWN", "provenance_authentication": "UNKNOWN",
        "interpretation": "Supplier date-only claims; no corporate action or account evidence is admitted.",
    }
    return leads, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zipfile", type=Path)
    parser.add_argument("--sha256", default=SAMPLE_SHA256)
    args = parser.parse_args()
    _, receipt = inspect_split_sample(args.zipfile, args.sha256)
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
