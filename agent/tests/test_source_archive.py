import hashlib
import json

import pytest

from backtest.loaders.source_archive import archive_new_capture, read_capture_bytes


@pytest.mark.parametrize('name', ['header.raw', 'exhibit.raw', 'primary.raw'])
def test_closed_new_source_roundtrip_receipt_unchanged_and_archive_tamper_rejected(tmp_path, name):
    path = tmp_path / name
    body = b'original SEC document\n' * 1000
    path.write_bytes(body)
    (tmp_path / 'result.json').write_text('{}')
    receipt = dict(path=str(path), bytes=len(body), captured_bytes_sha256=hashlib.sha256(body).hexdigest())
    original = json.dumps(receipt)
    record = archive_new_capture(receipt, owned_directory=tmp_path)
    assert read_capture_bytes(receipt) == body and json.dumps(receipt) == original
    assert record['stored_bytes'] < len(body)
    assert not path.exists()
    # Idempotent closed-file verification must not rewrite the source receipt.
    assert archive_new_capture(receipt, owned_directory=tmp_path) == record
    archive = tmp_path / (name + '.gz')
    encoded = archive.read_bytes()
    archive.write_bytes(encoded[:-2] + b'xx')
    with pytest.raises(ValueError, match='Archive identity'):
        read_capture_bytes(receipt)


def test_open_or_unowned_file_cannot_be_represented_as_closed_capture(tmp_path):
    path = tmp_path / 'header.raw'
    path.write_bytes(b'text')
    receipt = dict(path=str(path), bytes=4, captured_bytes_sha256=hashlib.sha256(b'text').hexdigest())
    with pytest.raises(ValueError, match='closed exact'):
        archive_new_capture(receipt, owned_directory=tmp_path)
    assert path.read_bytes() == b'text'


def test_original_size_or_bytes_cannot_be_bypassed_by_receipt(tmp_path):
    path = tmp_path / 'header.raw'
    path.write_bytes(b'changed')
    receipt = dict(path=str(path), bytes=4, captured_bytes_sha256='0' * 64)
    with pytest.raises(ValueError, match='size mismatch'):
        read_capture_bytes(receipt)
