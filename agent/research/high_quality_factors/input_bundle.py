"""Byte-bound local inputs for synthetic or unadmitted factor research.

The bundle verifies stored bytes and normalized in-memory inputs. It does not
establish that the caller's synthetic declaration is true, that source bytes
produced the panels, or that sources are licensed, point-in-time or complete.
Only caller-declared synthetic bundles may enter the fixture runner through
this module. Real/unadmitted bundles may be inspected but never run here.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, fields
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

import numpy as np
import pandas as pd

from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.research_runner import _inputs_hash, safe_run_research_fixture

FORMAT = "vibe-factor-input-bundle-v1"
FRAME_NAMES = ("raw_open", "raw_close", "adjusted_close", "membership", "membership_known_at",
               "session_open_at", "trade_status", "trade_status_known_at")
PANEL_FILES = {name: f"{name}.parquet" for name in FRAME_NAMES}
FIXED_FILES = set(PANEL_FILES.values()) | {"corporate_actions.json"}
ACTION_FIELDS = {field.name for field in fields(CorporateAction)}
TIME_FIELDS = {"effective_date", "known_at", "pay_date", "pay_available_at", "stock_available_at"}
SOURCE_RE = re.compile(r"^sources/[0-9]{4}\.bin$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def _stat_key(value):
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def _file_bytes(path: Path) -> bytes:
    """Read a regular final component without following a symbolic link."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("bundle input is not a regular file")
        chunks = []
        with os.fdopen(fd, "rb", closefd=False) as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                chunks.append(chunk)
        after = os.fstat(fd)
        if _stat_key(before) != _stat_key(after):
            raise ValueError("bundle input changed while reading")
        data = b"".join(chunks)
        if len(data) != after.st_size:
            raise ValueError("bundle input size changed while reading")
        return data
    finally:
        os.close(fd)


def _spec(data: bytes) -> dict:
    return {"sha256": sha256(data).hexdigest(), "bytes": len(data)}


def _stream_spec(stream) -> dict:
    digest, size = sha256(), 0
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
        size += len(chunk)
    return {"sha256": digest.hexdigest(), "bytes": size}


def _file_spec(path: Path) -> dict:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("bundle input is not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            result = _stream_spec(stream)
        after = os.fstat(fd)
        if _stat_key(before) != _stat_key(after) or result["bytes"] != after.st_size:
            raise ValueError("bundle input changed while hashing")
        return result
    finally:
        os.close(fd)


def _copy_source(source: Path, target: Path) -> dict:
    fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("source must be a regular file")
        digest, size = sha256(), 0
        with os.fdopen(fd, "rb", closefd=False) as src, target.open("xb") as out:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
                out.write(chunk)
        after = os.fstat(fd)
        if _stat_key(before) != _stat_key(after) or size != after.st_size:
            raise ValueError("source changed while copying")
        return {"sha256": digest.hexdigest(), "bytes": size}
    finally:
        os.close(fd)


def _read_parquet_checked(path: Path, expected: dict):
    """Hash and deserialize the same opened file descriptor; avoid loading it twice in RAM."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("bundle input is not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            if _stream_spec(stream) != expected:
                raise ValueError(f"bundle file mismatch: {path.name}")
            stream.seek(0)
            frame = pd.read_parquet(stream, engine="pyarrow")
            stream.seek(0)
            if _stream_spec(stream) != expected:
                raise ValueError(f"bundle file changed during load: {path.name}")
        after = os.fstat(fd)
        if _stat_key(before) != _stat_key(after):
            raise ValueError(f"bundle file changed during load: {path.name}")
        return frame
    finally:
        os.close(fd)


def _write_new(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)


def _validate_panels(frames: dict) -> None:
    if not isinstance(frames, dict) or set(frames) != set(FRAME_NAMES):
        raise ValueError("exactly the eight named input panels are required")
    reference = frames["raw_open"]
    if (not isinstance(reference, pd.DataFrame) or not isinstance(reference.index, pd.DatetimeIndex)
            or reference.index.tz is None or reference.index.hasnans or not reference.index.is_unique
            or not reference.index.is_monotonic_increasing or not len(reference.index)
            or not reference.columns.is_unique or not len(reference.columns)
            or any(not isinstance(name, str) or not name for name in reference.columns)):
        raise ValueError("invalid timezone-aware calendar or permanent ID columns")
    for name in FRAME_NAMES:
        value = frames[name]
        if name == "session_open_at":
            if (not isinstance(value, pd.Series) or value.name != name or not value.index.equals(reference.index)
                    or not isinstance(value.dtype, pd.DatetimeTZDtype)):
                raise ValueError("session_open_at must be an aligned named timezone-aware Series")
            continue
        if (not isinstance(value, pd.DataFrame) or not value.index.equals(reference.index)
                or not value.columns.equals(reference.columns)):
            raise ValueError(f"{name} must align exactly with raw_open")
        if name in {"raw_open", "raw_close", "adjusted_close"}:
            if any(not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_bool_dtype(dtype)
                   or pd.api.types.is_complex_dtype(dtype) for dtype in value.dtypes):
                raise ValueError(f"{name} must use real numeric dtypes")
        if name == "membership" and not all(pd.api.types.is_bool_dtype(dtype) for dtype in value.dtypes):
            raise ValueError("membership must use boolean dtypes")
        if name in {"membership_known_at", "trade_status_known_at"}:
            if not all(isinstance(dtype, pd.DatetimeTZDtype) for dtype in value.dtypes):
                raise ValueError(f"{name} timestamps must have explicit timezones")
        if name == "trade_status":
            for column in value.columns:
                if any(not pd.isna(x) and (not isinstance(x, str) or x not in {"allowed", "blocked", "unknown"})
                       for x in value[column].array):
                    raise ValueError("trade status must be allowed, blocked, unknown or missing")


def _action_data(actions: list[CorporateAction]) -> list[dict]:
    if not isinstance(actions, list) or not all(isinstance(x, CorporateAction) for x in actions):
        raise ValueError("actions must be an explicit CorporateAction list")
    result = []
    for action in actions:
        row = asdict(action)
        for name in TIME_FIELDS:
            value = row[name]
            if value is None:
                continue
            timestamp = pd.Timestamp(value)
            if pd.isna(timestamp) or timestamp.tz is None:
                raise ValueError(f"action {name} requires a timezone-aware timestamp")
            row[name] = timestamp.isoformat()
        for name in ("value", "stock_ratio"):
            value = row[name]
            if value is not None:
                if (isinstance(value, (bool, np.bool_))
                        or not isinstance(value, (int, float, np.integer, np.floating))):
                    raise ValueError("action numbers must be real, non-boolean and finite")
                value = int(value) if isinstance(value, (int, np.integer)) else float(value)
                if not math.isfinite(value):
                    raise ValueError("action numbers must be finite")
                row[name] = value
        if row["effective_date"] is None or row["known_at"] is None or row["value"] is None:
            raise ValueError("action effective date, known time and value are required")
        if any(not isinstance(row[name], str) or not row[name] for name in ("id", "kind", "currency")):
            raise ValueError("action ID, kind and currency are required")
        if any(row[name] is not None and (not isinstance(row[name], str) or not row[name])
               for name in ("successor_id", "entitlement_policy")):
            raise ValueError("optional action labels must be nonempty strings or null")
        result.append(row)
    return result


def _parse_actions(data: bytes) -> list[CorporateAction]:
    rows = _load_json(data)
    if not isinstance(rows, list):
        raise ValueError("actions JSON must be an array")
    parsed = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != ACTION_FIELDS:
            raise ValueError("action must explicitly contain every schema field")
        for name in TIME_FIELDS:
            if row[name] is not None:
                if not isinstance(row[name], str) or "T" not in row[name]:
                    raise ValueError("action timestamps must be explicit ISO instants")
                value = pd.Timestamp(row[name])
                if pd.isna(value) or value.tz is None:
                    raise ValueError("action timestamps must have explicit timezones")
                row[name] = value
        parsed.append(CorporateAction(**row))
    _action_data(parsed)
    return parsed


def _json_bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def _load_json(data: bytes):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=unique_pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite JSON number")))


def write_bundle(destination, frames, actions, *, kind, origin, sources):
    """Create once; never overwrite. An interrupted write remains incomplete.

    ``sources`` are local files copied into fixed names; their alleged origin,
    rights and relation to the panels are not authenticated by this operation.
    """
    if kind not in {"synthetic", "unadmitted_real"}:
        raise ValueError("kind must be synthetic or unadmitted_real")
    if (not isinstance(origin, dict) or set(origin) != {"description", "version", "license_status", "uri"}
            or any(not isinstance(x, str) or not x.strip() for x in origin.values())):
        raise ValueError("origin must explicitly contain description, version, license_status and uri")
    if not isinstance(sources, list) or not sources or len(sources) > 10000:
        raise ValueError("at least one and at most 10000 source files are required")
    _validate_panels(frames)
    action_rows = _action_data(actions)
    target = Path(destination)
    target.mkdir()  # exclusive: existing directories and symlinks are refused
    (target / "sources").mkdir()
    files = {}
    for i, source in enumerate(sources):
        name = f"sources/{i:04d}.bin"
        files[name] = _copy_source(Path(source), target / name)
    for name, filename in PANEL_FILES.items():
        value = frames[name]
        (value.to_frame() if isinstance(value, pd.Series) else value).to_parquet(target / filename, engine="pyarrow")
        files[filename] = _file_spec(target / filename)
    actions_bytes = _json_bytes(action_rows)
    _write_new(target / "corporate_actions.json", actions_bytes)
    files["corporate_actions.json"] = _spec(actions_bytes)
    manifest = {"format": FORMAT, "kind": kind, "origin": origin, "files": files,
                "normalized_input_sha256": _inputs_hash(frames, actions)}
    # Validate round-trip before declaring the directory complete.
    reread = _read_payload(target, manifest)
    if _inputs_hash(*reread) != manifest["normalized_input_sha256"]:
        raise ValueError("normalized input changed during parquet round-trip")
    if any(_file_spec(target / name) != spec for name, spec in files.items()):
        raise ValueError("bundle file changed during construction")
    _write_new(target / "manifest.json", _json_bytes(manifest))
    return manifest


def _read_payload(root: Path, manifest: dict):
    frames = {}
    for name, filename in PANEL_FILES.items():
        frame = _read_parquet_checked(root / filename, manifest["files"][filename])
        if name == "session_open_at":
            if list(frame.columns) != [name]:
                raise ValueError("session_open_at requires one explicitly named column")
            frames[name] = frame[name]
        else:
            frames[name] = frame
    data = _file_bytes(root / "corporate_actions.json")
    if _spec(data) != manifest["files"]["corporate_actions.json"]:
        raise ValueError("bundle file mismatch: corporate_actions.json")
    actions = _parse_actions(data)
    _validate_panels(frames)
    return frames, actions


def read_bundle(directory):
    """Verify exact file set, bytes, schema and canonical in-memory hashes."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("bundle root must be a non-symlink directory")
    manifest_bytes = _file_bytes(root / "manifest.json")
    manifest = _load_json(manifest_bytes)
    if (not isinstance(manifest, dict) or set(manifest) != {"format", "kind", "origin", "files", "normalized_input_sha256"}
            or manifest["format"] != FORMAT or manifest["kind"] not in {"synthetic", "unadmitted_real"}):
        raise ValueError("invalid bundle manifest")
    origin, files = manifest["origin"], manifest["files"]
    if (not isinstance(origin, dict) or set(origin) != {"description", "version", "license_status", "uri"}
            or any(not isinstance(x, str) or not x.strip() for x in origin.values())
            or not isinstance(files, dict)):
        raise ValueError("invalid bundle origin or file table")
    source_names = sorted(name for name in files if SOURCE_RE.fullmatch(name))
    if not source_names or set(files) != FIXED_FILES | set(source_names):
        raise ValueError("bundle file names are missing, extra or unsafe")
    if source_names != [f"sources/{i:04d}.bin" for i in range(len(source_names))]:
        raise ValueError("bundle sources must have consecutive fixed names")
    if (root / "sources").is_symlink() or not (root / "sources").is_dir():
        raise ValueError("bundle sources must be a non-symlink directory")
    if {p.name for p in root.iterdir()} != FIXED_FILES | {"manifest.json", "sources"}:
        raise ValueError("unexpected bundle root entries")
    if {p.name for p in (root / "sources").iterdir()} != {name.split("/")[1] for name in source_names}:
        raise ValueError("unexpected source entries")
    for name, spec in files.items():
        if (not isinstance(spec, dict) or set(spec) != {"sha256", "bytes"}
                or not isinstance(spec["sha256"], str) or not SHA_RE.fullmatch(spec["sha256"])
                or isinstance(spec["bytes"], bool) or not isinstance(spec["bytes"], int) or spec["bytes"] < 0):
            raise ValueError("invalid file fingerprint")
        if _file_spec(root / name) != spec:
            raise ValueError(f"bundle file mismatch: {name}")
    frames, actions = _read_payload(root, manifest)
    if _inputs_hash(frames, actions) != manifest["normalized_input_sha256"]:
        raise ValueError("bundle normalized input mismatch")
    # Inputs and source bytes must still match after panel deserialization.
    for name, spec in files.items():
        if _file_spec(root / name) != spec:
            raise ValueError(f"bundle file changed during load: {name}")
    if _file_bytes(root / "manifest.json") != manifest_bytes:
        raise ValueError("bundle manifest changed during load")
    return frames, actions, manifest, manifest_bytes


def _execute(directory):
    entrypoint = Path(__file__).resolve()
    protocol = entrypoint.with_name("INPUT_BUNDLE.md")
    entry_before = _file_spec(entrypoint)
    protocol_before = _file_spec(protocol)
    frames, actions, manifest, manifest_bytes = read_bundle(directory)
    if manifest["kind"] != "synthetic":
        raise ValueError("unadmitted real input cannot enter the fixture runner")
    root = Path(directory)
    result = safe_run_research_fixture(**frames, corporate_actions=actions)
    if _file_bytes(root / "manifest.json") != manifest_bytes:
        raise ValueError("bundle manifest changed during run")
    for name, expected in manifest["files"].items():
        if _file_spec(root / name) != expected:
            raise ValueError(f"bundle file changed during run: {name}")
    if _file_spec(entrypoint) != entry_before:
        raise ValueError("bundle entrypoint changed during run")
    if _file_spec(protocol) != protocol_before:
        raise ValueError("bundle protocol changed during run")
    return {"status": "UNKNOWN", "bundle_format": FORMAT,
            "bundle_manifest_sha256": sha256(manifest_bytes).hexdigest(),
            "entrypoint_file_sha256": entry_before["sha256"],
            "bundle_protocol_sha256": protocol_before["sha256"], "pyarrow_version": version("pyarrow"),
            "kind_is_unauthenticated_caller_declaration": True,
            "limitations": "Source origin, rights, transformation and point-in-time completeness remain unverified.",
            "result": result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "run"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    # A receipt inside the input tree would mutate the validated bundle. Check
    # both lexical and resolved paths, including aliases through symlinks.
    lexical_root = Path(os.path.abspath(args.directory))
    lexical_output = Path(os.path.abspath(args.output))
    resolved_root = args.directory.resolve()
    resolved_output = args.output.resolve()
    if (lexical_output == lexical_root or lexical_root in lexical_output.parents
            or resolved_output == resolved_root or resolved_root in resolved_output.parents):
        raise ValueError("receipt output must be outside the bundle tree")
    # Create the receipt before reading anything; even a rejected bundle gets
    # a retained UNKNOWN failure, and an existing result is never overwritten.
    with args.output.open("xb") as output:
        try:
            if args.command == "inspect":
                _, _, manifest, manifest_bytes = read_bundle(args.directory)
                if _file_bytes(args.directory / "manifest.json") != manifest_bytes:
                    raise ValueError("bundle manifest changed during inspection")
                receipt = {"status": "UNKNOWN", "outcome": "inspected_not_admitted", "kind": manifest["kind"],
                           "bundle_manifest_sha256": sha256(manifest_bytes).hexdigest(),
                           "limitations": "Byte checks do not establish origin, rights, transformation or PIT completeness."}
            else:
                receipt = _execute(args.directory)
            failed = args.command == "run" and receipt["result"]["outcome"] == "failed"
        except Exception as exc:
            receipt = {"status": "UNKNOWN", "outcome": "failed", "failure": type(exc).__name__,
                       "reason": str(exc)[:500], "bundle_format": FORMAT}
            failed = True
        output.write(_json_bytes(receipt))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
