"""Stream content hashes for frozen research inputs and verify a receipt.

Hashes identify the bytes inspected; they do not prove licensing, completeness,
point-in-time availability or financial validity. The caller selects and stores
the receipt and must record source versions and permissions separately.
"""

from hashlib import sha256
from pathlib import Path


def fingerprint_files(paths):
    """Return deterministic SHA-256 and byte count per caller-supplied label.

    ``paths`` maps stable, nonempty logical labels to local regular files. File
    bytes are streamed. Paths are omitted from the receipt so machine-specific
    or private directory names are not inadvertently published.
    """
    if not isinstance(paths, dict) or not paths:
        raise ValueError("paths must be a nonempty label-to-file mapping")
    if any(not isinstance(label, str) or not label.strip() for label in paths):
        raise ValueError("labels must be nonempty strings")
    result = {}
    for label in sorted(paths):
        path = Path(paths[label])
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{label}: expected a regular, non-symlink file")
        before = path.stat()
        digest, size = sha256(), 0
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        after = path.stat()
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                or size != after.st_size):
            raise ValueError(f"{label}: file changed during hashing")
        result[label] = {"sha256": digest.hexdigest(), "bytes": size}
    return result


def verify_files(paths, receipt):
    """Return True only if all supplied labels and byte fingerprints match."""
    if not isinstance(receipt, dict):
        raise ValueError("receipt must be a fingerprint mapping")
    return fingerprint_files(paths) == receipt
