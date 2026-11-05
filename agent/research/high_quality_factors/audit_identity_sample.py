"""Compare a small public SEC-evidence identity sample with membership labels.

This is a label/interval comparison only. Issuer tickers, even on an exact
match, are not exchange-certified security identifiers, historical knowledge
timestamps, price joins or corporate-action evidence. No identities are
admitted and no factor outcomes are calculated.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd


ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "data/persistfolio_crosswalk_sample_20261030/sample.zip"
MEMBERSHIP = ROOT / "data/sp500_20261031/membership_intervals.parquet"
SAMPLE_HASH = "36e6fd2e72dbf593f8fad905280d75e6707d487a592b6d563cc2c0cf66b81255"
MEMBERSHIP_HASH = "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0"
TIERS = ("A", "B", "B2_FTD", "INFERRED", "C_UNRESOLVED")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def compare(sample: pd.DataFrame, members: pd.DataFrame) -> dict:
    """Return aggregate exact-label overlaps with no asserted identity join."""
    s_required = {"row_id", "security_id", "ticker", "segment_start", "segment_end_exclusive", "days", "evidence_tier", "exchange_listing_certified"}
    m_required = {"ticker", "start", "end"}
    if not s_required <= set(sample) or not m_required <= set(members):
        raise ValueError("missing sample or membership columns")
    s, m = sample.copy(), members.copy()
    if s.row_id.isna().any() or s.row_id.duplicated().any() or s.security_id.isna().any():
        raise ValueError("missing or duplicate sample identity")
    if not s.evidence_tier.isin(TIERS).all() or not s.exchange_listing_certified.eq("NO").all():
        raise ValueError("unexpected identity tier or certification")
    if m.ticker.isna().any():
        raise ValueError("missing source membership label")
    for column in ("segment_start", "segment_end_exclusive"):
        s[column] = pd.to_datetime(s[column], errors="raise")
    for column in ("start", "end"):
        m[column] = pd.to_datetime(m[column], errors="raise")
    if (s.segment_start.isna().any() or s.segment_end_exclusive.isna().any()
            or (s.segment_start >= s.segment_end_exclusive).any()
            or m.start.isna().any() or (m.end.notna() & (m.start >= m.end)).any()):
        raise ValueError("invalid half-open interval")
    days = pd.to_numeric(s.days, errors="raise")
    if not days.eq((s.segment_end_exclusive - s.segment_start).dt.days).all():
        raise ValueError("sample segment day count mismatch")
    for _, group in s.sort_values("segment_start").groupby("security_id", sort=False):
        if len(group) > 1 and (group.segment_start.iloc[1:].to_numpy() < group.segment_end_exclusive.iloc[:-1].to_numpy()).any():
            raise ValueError("overlapping sample identity segments")
    # Duplicate source label spells would double-count overlap days.
    for _, group in m.sort_values("start").groupby("ticker", sort=False):
        if len(group) > 1:
            previous_end = group.end.iloc[:-1].fillna(pd.Timestamp.max).to_numpy()
            if (group.start.iloc[1:].to_numpy() < previous_end).any():
                raise ValueError("overlapping membership spells for one label")
    labelled = s[s.ticker.notna() & s.ticker.ne("")]
    pairs = labelled.merge(m, on="ticker", how="inner", validate="many_to_many")
    end = pairs.end.fillna(pairs.segment_end_exclusive)
    overlap_start = pairs[["segment_start", "start"]].max(axis=1)
    overlap_end = pd.concat([pairs.segment_end_exclusive, end], axis=1).min(axis=1)
    pairs["overlap_days"] = (overlap_end - overlap_start).dt.days.clip(lower=0)
    pairs = pairs[pairs.overlap_days > 0]
    matches = pairs.groupby("row_id", sort=False).overlap_days.sum()
    s["exact_label_overlap_days"] = s.row_id.map(matches).fillna(0).astype(int)
    if (s.exact_label_overlap_days > days).any():
        raise ValueError("overlap exceeds sample segment")
    matched_ids = set(s.loc[s.exact_label_overlap_days.gt(0), "security_id"])
    tier_counts = {}
    for tier in TIERS:
        part = s[s.evidence_tier.eq(tier)]
        tier_counts[tier] = {
            "sample_segments": len(part),
            "sample_calendar_days": int(pd.to_numeric(part.days).sum()),
            "segments_with_exact_label_overlap": int(part.exact_label_overlap_days.gt(0).sum()),
            "exact_label_overlap_calendar_days": int(part.exact_label_overlap_days.sum()),
        }
    return {
        "status": "identity_not_verified",
        "sample_segments": len(s),
        "sample_security_ids": int(s.security_id.nunique()),
        "sample_security_ids_with_exact_label_overlap": len(matched_ids),
        "sample_security_ids_without_exact_label_overlap": int(s.security_id.nunique() - len(matched_ids)),
        "sample_nonempty_ticker_labels": int(labelled.ticker.nunique()),
        "source_unique_membership_labels": int(m.ticker.nunique()),
        "source_labels_with_exact_overlap": int(pairs.ticker.nunique()),
        "source_labels_without_exact_overlap": int(m.ticker.nunique() - pairs.ticker.nunique()),
        "sample_start": str(s.segment_start.min().date()),
        "sample_end_exclusive": str(s.segment_end_exclusive.max().date()),
        "by_evidence_tier": tier_counts,
        "interpretation": "Exact label and overlapping interval only; not a security-level mapping, exchange listing, tradability, data availability, or price-join validation.",
        "limitations": ["small free sample is not a point-in-time exchange-wide universe",
                        "issuer CIK is not security-level identity and tiers include inferred and unresolved intervals",
                        "historical price, event and information-availability timestamps remain unaudited",
                        "no label normalization, suffix removal or identity repair was attempted"],
    }


def verify_inputs(sample: Path, membership: Path, *, phase: str) -> None:
    """Reject changed source bytes; equality does not establish provenance."""
    if sha256(sample) != SAMPLE_HASH or sha256(membership) != MEMBERSHIP_HASH:
        raise ValueError(f"input SHA-256 mismatch {phase}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=SAMPLE)
    parser.add_argument("--membership", type=Path, default=MEMBERSHIP)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    verify_inputs(args.sample, args.membership, phase="before read")
    with ZipFile(args.sample) as archive:
        sample = pd.read_csv(io.BytesIO(archive.read("sample.csv")), dtype="string")
    members = pd.read_parquet(args.membership)
    result = compare(sample, members)
    result["inputs"] = {"sample_sha256": SAMPLE_HASH, "membership_sha256": MEMBERSHIP_HASH,
                        "sample_url": "https://www.persistfolio.com/datasets/sp500-historical-security-crosswalk/sample.zip",
                        "sample_observed_by_utc": "2026-11-02T16:30:18Z",
                        "membership_release": "https://github.com/Johnbrick123/sp500-data/releases/tag/data"}
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    verify_inputs(args.sample, args.membership, phase="after read")
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
