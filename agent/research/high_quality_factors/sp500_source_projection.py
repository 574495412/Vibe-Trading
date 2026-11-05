"""Preserve one pinned public vendor file as an unadmitted provider-value layer.

Every source row, column value, null, NaN and row order is retained. Renaming
does not turn a provider label into a permanent ID, a date into an available
time, or provider prices into raw, tradable or point-in-time prices. No signal,
selection, return, fill or account is computed.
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

import pyarrow as pa
import pyarrow.parquet as pq

SOURCE_SHA256 = "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26"
SOURCE_NAMES = ("date", "ticker", "open", "high", "low", "close", "volume", "adj_close",
                "dividends", "stock_splits", "source")
OUTPUT_NAMES = tuple("provider_" + name for name in SOURCE_NAMES)
EXPECTED_TYPES = (pa.timestamp("us"), pa.large_string(), *(pa.float64() for _ in range(8)), pa.string())


def digest_stream(stream):
    stream.seek(0)
    digest, size = sha256(), 0
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
        size += len(chunk)
    return {"sha256": digest.hexdigest(), "bytes": size}


def file_spec(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("expected regular non-symlink input")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            result = digest_stream(stream)
        after = os.fstat(fd)
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                or result["bytes"] != after.st_size):
            raise ValueError("file changed while hashing")
        return result
    finally:
        os.close(fd)


def schema_description(schema):
    return [{"name": field.name, "type": str(field.type), "nullable": field.nullable}
            for field in schema]


def project(source, output, *, expected_sha=SOURCE_SHA256):
    """Stream a pinned file to an exclusively created provider-only Parquet."""
    source, output = Path(source), Path(output)
    producer_before = file_spec(Path(__file__).resolve())
    fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("source must be a regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            source_before = digest_stream(stream)
            if source_before["sha256"] != expected_sha:
                raise ValueError("source SHA-256 does not match the pinned release")
            stream.seek(0)
            original = pq.ParquetFile(stream)
            schema = original.schema_arrow
            if tuple(schema.names) != SOURCE_NAMES or tuple(field.type for field in schema) != EXPECTED_TYPES:
                raise ValueError("source schema does not match the frozen provider schema")
            projected_schema = pa.schema([pa.field(name, field.type, nullable=field.nullable, metadata=field.metadata)
                                          for name, field in zip(OUTPUT_NAMES, schema)])
            groups, row_count = [], 0
            with output.open("xb") as target:
                with pq.ParquetWriter(target, projected_schema, compression="zstd") as writer:
                    for i in range(original.num_row_groups):
                        table = original.read_row_group(i).rename_columns(OUTPUT_NAMES).replace_schema_metadata(None)
                        groups.append(table.num_rows)
                        row_count += table.num_rows
                        writer.write_table(table, row_group_size=max(table.num_rows, 1))
            stream.seek(0)
            source_after = digest_stream(stream)
            after = os.fstat(fd)
        if (source_before != source_after
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("source changed during projection")
        if file_spec(Path(__file__).resolve()) != producer_before:
            raise ValueError("projection code changed during execution")
        if row_count != original.metadata.num_rows:
            raise ValueError("source row count changed during projection")
        return {"status": "NOT_ADMITTED", "kind": "provider_values_only_no_factor",
                "source": source_before, "projected": file_spec(output),
                "producer_file": producer_before, "source_schema": schema_description(schema),
                "source_schema_serialized_sha256": sha256(schema.serialize().to_pybytes()).hexdigest(),
                "source_schema_metadata_base64": [{"key": base64.b64encode(k).decode("ascii"),
                                                    "value": base64.b64encode(v).decode("ascii")}
                                                   for k, v in sorted((schema.metadata or {}).items())],
                "projected_schema_metadata_base64": [],
                "projected_schema": schema_description(projected_schema),
                "column_mapping": [{"source": old, "projected": new} for old, new in zip(SOURCE_NAMES, OUTPUT_NAMES)],
                "source_row_groups": len(groups), "row_group_rows": groups, "rows": row_count,
                "runtime": {"python": sys.version.split()[0], "pyarrow": pa.__version__},
                "limitations": ["Provider labels are not verified permanent security IDs.",
                                "Provider price basis, execution, PIT, licensing and event completeness remain unknown.",
                                "Source date labels are not publication or availability timestamps.",
                                "Hashes do not prove authenticity or bind imported Python bytecode to source files."]}
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args(argv)
    paths = [p.resolve() for p in (args.source, args.output, args.receipt)]
    if len(set(paths)) != 3:
        raise ValueError("source, output and receipt must be distinct")
    with args.receipt.open("x") as receipt_file:
        try:
            receipt = project(args.source, args.output)
            failed = False
        except Exception as exc:
            receipt = {"status": "NOT_ADMITTED", "outcome": "failed", "failure": type(exc).__name__,
                       "reason": str(exc)[:500]}
            failed = True
        json.dump(receipt, receipt_file, sort_keys=True, indent=2, allow_nan=False)
        receipt_file.write("\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
