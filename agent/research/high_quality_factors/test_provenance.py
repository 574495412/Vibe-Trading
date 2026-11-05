import hashlib

import pytest

from research.high_quality_factors.provenance import fingerprint_files, verify_files


def test_hash_receipt_is_deterministic_and_detects_byte_or_label_changes(tmp_path):
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    first.write_bytes(b"date,id\n2024-01-01,A\n")
    second.write_bytes(b"actions\n")
    paths = {"prices": first, "events": second}
    receipt = fingerprint_files(paths)
    assert list(receipt) == ["events", "prices"]
    assert receipt["prices"]["sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    assert verify_files(paths, receipt)
    assert not verify_files({"prices": first}, receipt)
    first.write_bytes(b"date,id\n2024-01-01,B\n")
    assert not verify_files(paths, receipt)


def test_missing_files_empty_mappings_and_symlinks_fail_closed(tmp_path):
    with pytest.raises(ValueError, match="nonempty"):
        fingerprint_files({})
    with pytest.raises(ValueError, match="regular"):
        fingerprint_files({"missing": tmp_path / "missing.csv"})
    target = tmp_path / "target"
    target.write_text("data")
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        fingerprint_files({"data": link})
