"""Synthetic boundary checks for the issuer-label comparison."""

import pandas as pd
import pytest
import sys
from zipfile import ZipFile

from research.high_quality_factors.audit_identity_sample import compare


def inputs():
    sample = pd.DataFrame([
        {"row_id": "one", "security_id": "S1", "ticker": "AAA", "segment_start": "2020-01-01", "segment_end_exclusive": "2020-01-06", "days": 5, "evidence_tier": "B", "exchange_listing_certified": "NO"},
        {"row_id": "two", "security_id": "S1", "ticker": "BBB", "segment_start": "2020-01-06", "segment_end_exclusive": "2020-01-09", "days": 3, "evidence_tier": "INFERRED", "exchange_listing_certified": "NO"},
        {"row_id": "three", "security_id": "S2", "ticker": None, "segment_start": "2020-01-01", "segment_end_exclusive": "2020-01-03", "days": 2, "evidence_tier": "C_UNRESOLVED", "exchange_listing_certified": "NO"},
    ])
    membership = pd.DataFrame([
        {"ticker": "AAA", "start": "2020-01-03", "end": "2020-01-08"},
        {"ticker": "BBB", "start": "2020-01-07", "end": None},
        {"ticker": "AAA-202001", "start": "2020-01-01", "end": None},
    ])
    return sample, membership


def test_half_open_overlap_and_inferred_tier_remain_separate():
    result = compare(*inputs())
    assert result["status"] == "identity_not_verified"
    assert result["sample_security_ids"] == 2
    assert result["sample_security_ids_with_exact_label_overlap"] == 1
    assert result["source_labels_with_exact_overlap"] == 2
    assert result["source_labels_without_exact_overlap"] == 1  # suffix is never stripped
    assert result["by_evidence_tier"]["B"]["exact_label_overlap_calendar_days"] == 3
    assert result["by_evidence_tier"]["INFERRED"]["exact_label_overlap_calendar_days"] == 2
    assert result["by_evidence_tier"]["C_UNRESOLVED"]["exact_label_overlap_calendar_days"] == 0


def test_rejects_source_and_sample_overlaps_instead_of_double_counting():
    sample, membership = inputs()
    overlap = pd.DataFrame([{"ticker": "AAA", "start": "2020-01-04", "end": None}])
    with pytest.raises(ValueError, match="overlapping membership spells"):
        compare(sample, pd.concat([membership, overlap], ignore_index=True))
    sample.loc[1, ["segment_start", "days"]] = ["2020-01-05", 4]
    with pytest.raises(ValueError, match="overlapping sample"):
        compare(sample, membership)


@pytest.mark.parametrize("column,value", [("days", 4), ("evidence_tier", "verified"), ("exchange_listing_certified", "YES")])
def test_unknown_quality_or_bad_duration_fail_closed(column, value):
    sample, membership = inputs()
    sample.loc[0, column] = value
    with pytest.raises(ValueError):
        compare(sample, membership)


@pytest.mark.parametrize("target", ["sample", "membership"])
def test_input_change_during_comparison_rejects_and_does_not_write_receipt(target, tmp_path, monkeypatch):
    from research.high_quality_factors import audit_identity_sample as audit

    sample, membership = inputs()
    sample_path, membership_path = tmp_path / "sample.zip", tmp_path / "membership.parquet"
    with ZipFile(sample_path, "w") as archive:
        archive.writestr("sample.csv", sample.to_csv(index=False))
    membership_path.write_bytes(b"synthetic parquet placeholder")
    monkeypatch.setattr(audit, "SAMPLE_HASH", audit.sha256(sample_path))
    monkeypatch.setattr(audit, "MEMBERSHIP_HASH", audit.sha256(membership_path))
    output = tmp_path / "receipt.json"
    monkeypatch.setattr(sys, "argv", ["identity-audit", "--sample", str(sample_path),
                                     "--membership", str(membership_path), "--output", str(output)])
    original_compare = audit.compare
    monkeypatch.setattr(audit.pd, "read_parquet", lambda path: membership.copy())

    def corrupt_after_read(*args):
        result = original_compare(*args)
        path = sample_path if target == "sample" else membership_path
        data = bytearray(path.read_bytes())
        data[-1] ^= 1  # Same length; mutation happens after parse/comparison.
        path.write_bytes(data)
        return result

    monkeypatch.setattr(audit, "compare", corrupt_after_read)
    with pytest.raises(ValueError, match="SHA-256 mismatch after read"):
        audit.main()
    assert not output.exists()


def test_wrong_input_hash_fails_before_parquet_read(tmp_path, monkeypatch):
    from research.high_quality_factors import audit_identity_sample as audit

    sample_path, membership_path = tmp_path / "sample.zip", tmp_path / "membership.parquet"
    sample_path.write_bytes(b"wrong sample")
    membership_path.write_bytes(b"unparsed bytes")
    monkeypatch.setattr(sys, "argv", ["identity-audit", "--sample", str(sample_path),
                                     "--membership", str(membership_path)])

    def fail_if_read(*args, **kwargs):
        raise AssertionError("parquet should not be read")

    monkeypatch.setattr(audit.pd, "read_parquet", fail_if_read)
    with pytest.raises(ValueError, match="SHA-256 mismatch before read"):
        audit.main()
