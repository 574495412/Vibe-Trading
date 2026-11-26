"""Lossless storage of newly captured research bytes, without changing receipts.

Original logical source paths and byte hashes remain authoritative. Sidecars
describe storage encoding only and cannot alter source identities or timestamps.
"""
import gzip
import hashlib
import json
from pathlib import Path


def sha_bytes(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def read_capture_bytes(receipt: dict) -> bytes:
    path = Path(receipt['path'])
    expected_size = receipt['bytes']
    if not 0 <= expected_size <= 10 * 1024 * 1024:
        raise ValueError('Bounded original capture size required')
    if path.exists():
        if path.stat().st_size != expected_size:
            raise ValueError('Original size mismatch')
        body = path.read_bytes()
    else:
        sidecar = json.loads(path.with_name(path.name + '.storage.json').read_text())
        archive = path.with_name(path.name + '.gz')
        if (sidecar['logical_path'] != str(path) or sidecar['archive_path'] != str(archive)
                or sidecar['encoding'] != 'gzip' or sidecar['source_sha256'] != receipt['captured_bytes_sha256']
                or archive.stat().st_size > expected_size + 1024):
            raise ValueError('Exact bounded source storage mapping required')
        if sha_bytes(archive.read_bytes()) != sidecar['archive_sha256']:
            raise ValueError('Archive identity mismatch')
        with gzip.open(archive, 'rb') as stream:
            body = stream.read(expected_size + 1)
    if len(body) != expected_size or sha_bytes(body) != receipt['captured_bytes_sha256']:
        raise ValueError('Original captured byte identity mismatch')
    return body


def archive_new_capture(receipt: dict, *, owned_directory: Path) -> dict:
    """Reversibly encode this job's new closed source file after roundtrip proof.

    No existing project/user/sealed-study files are accepted. A committed result
    and exact original byte receipt must already exist in this owned event dir.
    """
    path = Path(receipt['path'])
    directory = owned_directory.resolve()
    if (path.parent.resolve() != directory or directory.is_symlink() or path.is_symlink()
            or path.name not in {'header.raw', 'exhibit.raw', 'primary.raw'} or not (directory / 'result.json').is_file()):
        raise ValueError('Only this job closed exact source files may be archived')
    storage = path.with_name(path.name + '.storage.json')
    archive = path.with_name(path.name + '.gz')
    if storage.exists():
        read_capture_bytes(receipt)
        return json.loads(storage.read_text())
    body = read_capture_bytes(receipt)
    before_blocks = path.stat().st_blocks * 512
    encoded = gzip.compress(body, compresslevel=6, mtime=0)
    if gzip.decompress(encoded) != body:
        raise ValueError('Lossless roundtrip failed')
    with archive.open('xb') as stream:
        stream.write(encoded)
    record = dict(logical_path=str(path), archive_path=str(archive), encoding='gzip',
                  source_sha256=sha_bytes(body), archive_sha256=sha_bytes(encoded),
                  source_bytes=len(body), stored_bytes=len(encoded),
                  before_allocated_bytes=before_blocks, after_allocated_bytes=archive.stat().st_blocks * 512,
                  original_source_receipt_unchanged=True)
    with storage.open('x') as output:
        json.dump(record, output, indent=2)
        output.write('\n')
    # Both complete representations are verified before replacing storage.
    if read_capture_bytes(receipt) != gzip.decompress(archive.read_bytes()):
        raise ValueError('Pre-representation-change identity failed')
    path.unlink()
    if read_capture_bytes(receipt) != body:
        raise ValueError('Transparent archived read failed')
    return record
