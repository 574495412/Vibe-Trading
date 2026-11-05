"""Independently compare every projected provider value with its source row.

No financial observations are printed or copied into the verification
receipt. This is byte/schema/row correspondence, not data admission.
"""
from __future__ import annotations

import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

SOURCE_SHA256 = "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26"
SOURCE_NAMES = ("date", "ticker", "open", "high", "low", "close", "volume", "adj_close",
                "dividends", "stock_splits", "source")
OUTPUT_NAMES = tuple("provider_" + name for name in SOURCE_NAMES)
EXPECTED_TYPES = (pa.timestamp("us"), pa.large_string(), *(pa.float64() for _ in range(8)), pa.string())


def _digest(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("expected regular non-symlink file")
        digest, count = sha256(), 0
        with os.fdopen(fd, "rb", closefd=False) as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
                count += len(block)
        after = os.fstat(fd)
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                or count != after.st_size):
            raise ValueError("file changed while hashing")
        return {"sha256": digest.hexdigest(), "bytes": count}
    finally:
        os.close(fd)


def _describe(schema):
    return [{"name": field.name, "type": str(field.type), "nullable": field.nullable} for field in schema]


def _same_column(left, right):
    """Compare null bitmap and exact non-null floating bits, including NaNs."""
    left, right = left.combine_chunks(), right.combine_chunks()
    if left.type != right.type or not left.is_null().equals(right.is_null()):
        return False
    if pa.types.is_float64(left.type):
        a = np.asarray(left.fill_null(0.0).to_numpy(zero_copy_only=False)).view(np.uint64)
        b = np.asarray(right.fill_null(0.0).to_numpy(zero_copy_only=False)).view(np.uint64)
        return bool(np.array_equal(a, b))
    return left.equals(right)


def verify(source, projected, producer_receipt, *, expected_sha=SOURCE_SHA256):
    source, projected, producer_receipt = map(Path, (source, projected, producer_receipt))
    paths = {"source": source, "projected": projected, "producer_receipt": producer_receipt,
             "verifier": Path(__file__).resolve(), "producer": Path(__file__).with_name("sp500_source_projection.py").resolve()}
    before = {name: _digest(path) for name, path in paths.items()}
    receipt = json.loads(producer_receipt.read_text())
    if (before["source"]["sha256"] != expected_sha or receipt.get("status") != "NOT_ADMITTED"
            or receipt.get("kind") != "provider_values_only_no_factor"
            or receipt.get("source") != before["source"] or receipt.get("projected") != before["projected"]
            or receipt.get("producer_file") != before["producer"]):
        raise ValueError("source, projected bytes or producer do not match the receipt")
    # Explicit handles ensure each ParquetFile reads a regular source, but no
    # claim is made against an adversarial directory replacement race.
    for path in (source, projected):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Parquet input must be a non-symlink regular file")
    original, result = pq.ParquetFile(source), pq.ParquetFile(projected)
    original_schema, output_schema = original.schema_arrow, result.schema_arrow
    if (tuple(original_schema.names) != SOURCE_NAMES or tuple(output_schema.names) != OUTPUT_NAMES
            or tuple(field.type for field in original_schema) != EXPECTED_TYPES
            or tuple(field.type for field in output_schema) != EXPECTED_TYPES
            or any(a.nullable != b.nullable or a.metadata != b.metadata for a, b in zip(original_schema, output_schema))):
        raise ValueError("field names, types, nullability or field metadata differ")
    metadata = [{"key": base64.b64encode(k).decode("ascii"), "value": base64.b64encode(v).decode("ascii")}
                for k, v in sorted((original_schema.metadata or {}).items())]
    if (receipt.get("source_schema") != _describe(original_schema)
            or receipt.get("projected_schema") != _describe(output_schema)
            or receipt.get("source_schema_serialized_sha256") != sha256(original_schema.serialize().to_pybytes()).hexdigest()
            or receipt.get("source_schema_metadata_base64") != metadata
            or receipt.get("projected_schema_metadata_base64") != [] or output_schema.metadata is not None
            or receipt.get("column_mapping") != [{"source": a, "projected": b} for a, b in zip(SOURCE_NAMES, OUTPUT_NAMES)]):
        raise ValueError("schema metadata or recorded column mapping mismatch")
    if (original.num_row_groups != result.num_row_groups
            or receipt.get("source_row_groups") != original.num_row_groups):
        raise ValueError("row group count differs")
    groups = []
    for group in range(original.num_row_groups):
        left, right = original.read_row_group(group), result.read_row_group(group)
        if left.num_rows != right.num_rows:
            raise ValueError(f"row count differs in group {group}")
        groups.append(left.num_rows)
        for index, name in enumerate(SOURCE_NAMES):
            if not _same_column(left.column(index), right.column(index)):
                raise ValueError(f"source value, null or floating bits differ in group {group}, column {name}")
    if (groups != receipt.get("row_group_rows") or sum(groups) != receipt.get("rows")
            or sum(groups) != original.metadata.num_rows or sum(groups) != result.metadata.num_rows):
        raise ValueError("row totals disagree")
    after = {name: _digest(path) for name, path in paths.items()}
    if before != after:
        raise ValueError("input, receipt or verification code changed during comparison")
    return {"status": "NOT_ADMITTED", "verification": "EXACT_SOURCE_ROW_CORRESPONDENCE",
            "source": before["source"], "projected": before["projected"],
            "producer_receipt": before["producer_receipt"], "producer_file": before["producer"],
            "verifier_file": before["verifier"], "row_groups": len(groups), "rows": sum(groups),
            "columns": len(SOURCE_NAMES), "float_comparison": "exact IEEE-754 bits for every non-null value",
            "nulls": "separate Arrow validity bitmap per column", "runtime": {"python": sys.version.split()[0],
                                                                                  "pyarrow": pa.__version__, "numpy": np.__version__},
            "limitations": ["Provider labels do not establish permanent security identity.",
                            "No claim of raw-price basis, tradability, PIT availability, rights or completeness.",
                            "File checks do not prove the code loaded in memory or resist adversarial filesystem races."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--projected", type=Path, required=True)
    parser.add_argument("--producer-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if len({p.resolve() for p in (args.source, args.projected, args.producer_receipt, args.output)}) != 4:
        raise ValueError("source, projection, producer receipt and output must be distinct")
    with args.output.open("x") as stream:
        try:
            receipt = verify(args.source, args.projected, args.producer_receipt)
            failed = False
        except Exception as exc:
            receipt = {"status": "NOT_ADMITTED", "verification": "FAILED", "failure": type(exc).__name__,
                       "reason": str(exc)[:500]}
            failed = True
        json.dump(receipt, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
