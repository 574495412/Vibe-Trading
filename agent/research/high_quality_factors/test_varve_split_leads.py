"""Source-boundary tests use invented records except for an optional sample audit."""
import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from research.high_quality_factors.varve_split_leads import (
    SAMPLE_SHA256, SPLIT_MEMBER, _REQUIRED, inspect_split_sample,
)


def _row(**overrides):
    row = {name: "" for name in _REQUIRED}
    row.update({"cik": "1234", "varve_id": "issuer-1", "company": "Example", "ticker": "EX",
                "type": "forward_split", "ratio": "2-for-1", "factor": "2.0",
                "announced": "2021-04-01", "record_date": "2021-04-08",
                "payable_date": "2021-04-09", "ex_date": "2021-04-12",
                "ex_date_source": "derived_payable_plus_1_session", "confidence": "high",
                "announce_accession": "0000001234-21-000001"})
    row.update(overrides)
    return row


def _archive(path, rows, fields=None, extra=False):
    fieldnames = sorted(_REQUIRED) if fields is None else fields
    text = StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    with ZipFile(path, "w") as z:
        z.writestr(SPLIT_MEMBER, text.getvalue())
        if extra:
            z.writestr(SPLIT_MEMBER, text.getvalue())
    return sha256(path.read_bytes()).hexdigest()


def test_claims_keep_issuer_dates_and_unknowns_separate(tmp_path):
    path = tmp_path / "invented.zip"
    reverse = _row(type="reverse_split", ratio="1-for-8", factor="0.125", ticker="EX-B",
                   ex_date_source="stated_split_adjusted_trading_date")
    digest = _archive(path, [_row(), reverse])
    leads, receipt = inspect_split_sample(path, digest)
    assert len(leads) == 2 and leads[0].vendor_factor == 2 and leads[1].vendor_factor == 0.125
    assert leads[0].ex_date.isoformat() == "2021-04-12"
    assert all(x.known_at is None and x.permanent_security_id is None and x.account_available_at is None for x in leads)
    assert receipt["status"] == "NOT_ADMITTED" and receipt["known_at"] == "UNKNOWN"
    assert receipt["company_ids"] == 1 and receipt["company_date_duplicates"] == 1
    assert receipt["ex_date_sources"]["derived_payable_plus_1_session"] == 1


def test_integrity_failure_and_ambiguous_archive_fail_closed(tmp_path):
    path = tmp_path / "invented.zip"
    digest = _archive(path, [_row()])
    with pytest.raises(ValueError, match="SHA-256"):
        inspect_split_sample(path, "0" * 64)
    path.write_bytes(path.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="SHA-256"):
        inspect_split_sample(path, digest)
    with pytest.warns(UserWarning, match="Duplicate name"):
        digest = _archive(path, [_row()], extra=True)
    with pytest.raises(ValueError, match="members"):
        inspect_split_sample(path, digest)


def test_corruption_is_detected_even_if_local_sha_is_recomputed(tmp_path):
    path = tmp_path / "invented.zip"
    _archive(path, [_row()])
    body = path.read_bytes()
    assert body.count(b"issuer-1") == 1
    body = body.replace(b"issuer-1", b"issuer-2", 1)
    path.write_bytes(body)
    digest = sha256(body).hexdigest()
    with pytest.raises(ValueError, match="CRC"):
        inspect_split_sample(path, digest)


@pytest.mark.parametrize("override", [
    {"factor": "0.5"}, {"factor": "NaN"}, {"ratio": "0-for-1"},
    {"type": "reverse_split", "ratio": "2-for-1"},
    {"ex_date": "20210412"}, {"announce_accession": "not-an-accession"},
])
def test_bad_claims_are_not_silently_normalized(tmp_path, override):
    path = tmp_path / "invented.zip"
    digest = _archive(path, [_row(**override)])
    with pytest.raises(ValueError):
        inspect_split_sample(path, digest)


def test_missing_required_column_rejected(tmp_path):
    path = tmp_path / "invented.zip"
    digest = _archive(path, [_row()], sorted(_REQUIRED - {"ex_date"}))
    with pytest.raises(ValueError, match="columns"):
        inspect_split_sample(path, digest)


def test_downloaded_sample_if_present():
    path = Path(__file__).parent / "data/varve_free_sample_20261103/varve_data_free_sample.zip"
    if not path.is_file():
        pytest.skip("provider sample is optional, Git-ignored and not redistributed")
    leads, receipt = inspect_split_sample(path, SAMPLE_SHA256)
    assert receipt["split_rows"] == 14 and receipt["company_ids"] == 10
    assert receipt["ex_dates_2004_2025"] == 13
    assert receipt["ex_date_sources"]["derived_payable_plus_1_session"] == 2
    assert all(row.known_at is None and row.permanent_security_id is None for row in leads)
