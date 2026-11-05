"""Versioned-input bundle v2 for unadmitted or synthetic as-of research.

Original source bytes and the complete, ordered version table are bound to
normalized input hashes. No static adjusted-price panel is fabricated. A
caller-declared synthetic bundle can run a fixture; that label is not
authenticated. Real/unadmitted bundles can be inspected but not run here.
Hashes do not establish provenance, rights, historical availability, price
adjustment coherence, transformation correctness or complete security identity.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.metadata import version
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from research.high_quality_factors.asof_research_runner import run_asof_fixture, summarize_asof_run
from research.high_quality_factors.input_bundle import (
    SHA_RE, SOURCE_RE, _action_data, _copy_source, _file_bytes, _file_spec,
    _json_bytes, _load_json, _parse_actions, _read_parquet_checked, _spec, _write_new,
)
from research.high_quality_factors.research_runner import _inputs_hash

FORMAT = "vibe-factor-asof-input-bundle-v2"
FRAME_NAMES = ("raw_open", "raw_close", "versions", "membership", "membership_known_at",
               "session_open_at", "trade_status", "trade_status_known_at")
PANEL_FILES = {name: f"{name}.parquet" for name in FRAME_NAMES}
FIXED_FILES = set(PANEL_FILES.values()) | {"corporate_actions.json"}
VERSION_FIELDS = {"id", "price_date", "known_at", "revision_id", "state", "adjusted_close"}


def _validate_frames(frames):
    if not isinstance(frames, dict) or set(frames) != set(FRAME_NAMES):
        raise ValueError("exactly the eight named as-of input frames are required")
    reference = frames["raw_open"]
    if (not isinstance(reference, pd.DataFrame) or not isinstance(reference.index, pd.DatetimeIndex)
            or reference.index.tz is None or reference.index.hasnans or not reference.index.is_unique
            or not reference.index.is_monotonic_increasing or not len(reference.index)
            or not reference.columns.is_unique or not len(reference.columns)
            or any(not isinstance(name, str) or not name for name in reference.columns)):
        raise ValueError("invalid timezone-aware calendar or security labels")
    for name in FRAME_NAMES:
        data = frames[name]
        if name == "versions":
            continue
        if name == "session_open_at":
            if (not isinstance(data, pd.Series) or data.name != name or not data.index.equals(reference.index)
                    or not isinstance(data.dtype, pd.DatetimeTZDtype)):
                raise ValueError("session_open_at must be an aligned timezone-aware named Series")
            continue
        if (not isinstance(data, pd.DataFrame) or not data.index.equals(reference.index)
                or not data.columns.equals(reference.columns)):
            raise ValueError(f"{name} must align exactly with raw_open")
        if name in {"raw_open", "raw_close"} and any(
                not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_bool_dtype(dtype)
                or pd.api.types.is_complex_dtype(dtype) for dtype in data.dtypes):
            raise ValueError(f"{name} must use real numeric dtypes")
        if name == "membership" and not all(pd.api.types.is_bool_dtype(dtype) for dtype in data.dtypes):
            raise ValueError("membership must use boolean dtypes")
        if name in {"membership_known_at", "trade_status_known_at"} and not all(
                isinstance(dtype, pd.DatetimeTZDtype) for dtype in data.dtypes):
            raise ValueError(f"{name} requires timezone-aware timestamps")
        if name == "trade_status":
            for column in data.columns:
                if any(not pd.isna(x) and (not isinstance(x, str) or x not in {"allowed", "blocked", "unknown"})
                       for x in data[column].array):
                    raise ValueError("trade status must be allowed, blocked, unknown or missing")
    versions = frames["versions"]
    if (not isinstance(versions, pd.DataFrame) or not versions.columns.is_unique
            or set(versions.columns) != VERSION_FIELDS):
        raise ValueError("version table must have exactly the six named fields")
    for name in ("price_date", "known_at"):
        if not isinstance(versions[name].dtype, pd.DatetimeTZDtype) or versions[name].isna().any():
            raise ValueError(f"versions {name} requires nonmissing timezone-aware instants")
    dtype = versions["adjusted_close"].dtype
    if (not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_bool_dtype(dtype)
            or pd.api.types.is_complex_dtype(dtype)):
        raise ValueError("version prices must use a real numeric dtype")
    if (any(not isinstance(x, str) or not x for x in versions["id"])
            or any(not isinstance(x, str) or not x for x in versions["revision_id"])
            or any(not isinstance(x, str) or x not in {"value", "missing", "withdrawn"} for x in versions["state"])
            or not versions["id"].isin(reference.columns).all()
            or not versions["price_date"].isin(reference.index).all()
            or (versions["known_at"] < versions["price_date"]).any()
            or versions.loc[versions["state"].isin(["missing", "withdrawn"]), "adjusted_close"].notna().any()):
        raise ValueError("invalid version ID, state, timestamp or missing-value record")


def _origin_valid(origin):
    return (isinstance(origin, dict) and set(origin) == {"description", "version", "license_status", "uri"}
            and all(isinstance(x, str) and x.strip() for x in origin.values()))


def _payload(root, manifest):
    frames = {}
    for name, filename in PANEL_FILES.items():
        data = _read_parquet_checked(root / filename, manifest["files"][filename])
        if name == "session_open_at":
            if list(data.columns) != [name]:
                raise ValueError("session_open_at must contain one named column")
            data = data[name]
        frames[name] = data
    action_bytes = _file_bytes(root / "corporate_actions.json")
    if _spec(action_bytes) != manifest["files"]["corporate_actions.json"]:
        raise ValueError("corporate action bytes mismatch")
    actions = _parse_actions(action_bytes)
    _validate_frames(frames)
    return frames, actions


def write_asof_bundle(destination, frames, actions, *, kind, origin, sources):
    """Create a new bundle; never overwrite an existing directory or file."""
    if kind not in {"synthetic", "unadmitted_real"} or not _origin_valid(origin):
        raise ValueError("invalid kind or explicit origin")
    if not isinstance(sources, list) or not sources or len(sources) > 10000:
        raise ValueError("between 1 and 10000 explicit source files are required")
    _validate_frames(frames)
    rows = _action_data(actions)
    root = Path(destination)
    root.mkdir()
    (root / "sources").mkdir()
    files = {}
    for i, path in enumerate(sources):
        name = f"sources/{i:04d}.bin"
        files[name] = _copy_source(Path(path), root / name)
    for name, filename in PANEL_FILES.items():
        data = frames[name]
        (data.to_frame() if isinstance(data, pd.Series) else data).to_parquet(root / filename, engine="pyarrow")
        files[filename] = _file_spec(root / filename)
    actions_bytes = _json_bytes(rows)
    _write_new(root / "corporate_actions.json", actions_bytes)
    files["corporate_actions.json"] = _spec(actions_bytes)
    manifest = {"format": FORMAT, "kind": kind, "origin": origin, "files": files,
                "normalized_input_sha256": _inputs_hash(frames, actions)}
    reread = _payload(root, manifest)
    if _inputs_hash(*reread) != manifest["normalized_input_sha256"]:
        raise ValueError("as-of inputs changed during parquet round-trip")
    if any(_file_spec(root / name) != spec for name, spec in files.items()):
        raise ValueError("as-of bundle file changed during construction")
    _write_new(root / "manifest.json", _json_bytes(manifest))
    return manifest


def read_asof_bundle(directory):
    """Verify exact file set, bytes, schema and normalized inputs."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("bundle root must be a non-symlink directory")
    manifest_bytes = _file_bytes(root / "manifest.json")
    manifest = _load_json(manifest_bytes)
    if (not isinstance(manifest, dict) or set(manifest) != {"format", "kind", "origin", "files", "normalized_input_sha256"}
            or manifest["format"] != FORMAT or manifest["kind"] not in {"synthetic", "unadmitted_real"}
            or not _origin_valid(manifest["origin"]) or not isinstance(manifest["files"], dict)):
        raise ValueError("invalid as-of bundle manifest")
    files = manifest["files"]
    source_names = sorted(name for name in files if isinstance(name, str) and SOURCE_RE.fullmatch(name))
    if (not source_names or set(files) != FIXED_FILES | set(source_names)
            or source_names != [f"sources/{i:04d}.bin" for i in range(len(source_names))]):
        raise ValueError("as-of bundle file names are missing, extra or unsafe")
    sources = root / "sources"
    if sources.is_symlink() or not sources.is_dir():
        raise ValueError("sources must be a non-symlink directory")
    if {p.name for p in root.iterdir()} != FIXED_FILES | {"manifest.json", "sources"}:
        raise ValueError("unexpected bundle root entries")
    if {p.name for p in sources.iterdir()} != {name.split("/")[1] for name in source_names}:
        raise ValueError("unexpected source entries")
    for name, expected in files.items():
        if (not isinstance(expected, dict) or set(expected) != {"sha256", "bytes"}
                or not isinstance(expected["sha256"], str) or not SHA_RE.fullmatch(expected["sha256"])
                or isinstance(expected["bytes"], bool) or not isinstance(expected["bytes"], int)
                or expected["bytes"] < 0):
            raise ValueError("invalid bundle file fingerprint")
        if _file_spec(root / name) != expected:
            raise ValueError(f"as-of bundle file mismatch: {name}")
    frames, actions = _payload(root, manifest)
    if _inputs_hash(frames, actions) != manifest["normalized_input_sha256"]:
        raise ValueError("as-of bundle normalized input mismatch")
    if any(_file_spec(root / name) != expected for name, expected in files.items()):
        raise ValueError("as-of bundle file changed during load")
    if _file_bytes(root / "manifest.json") != manifest_bytes:
        raise ValueError("as-of bundle manifest changed during load")
    return frames, actions, manifest, manifest_bytes


def _run(directory):
    entrypoint = Path(__file__).resolve()
    shared = entrypoint.with_name("input_bundle.py")
    protocol = entrypoint.with_name("ASOF_INPUT_BUNDLE.md")
    entry_before, shared_before = _file_spec(entrypoint), _file_spec(shared)
    protocol_before = _file_spec(protocol)
    frames, actions, manifest, manifest_bytes = read_asof_bundle(directory)
    if manifest["kind"] != "synthetic":
        raise ValueError("unadmitted real input cannot enter the as-of fixture runner")
    result = run_asof_fixture(**frames, corporate_actions=actions)
    if result.input_sha256 != manifest["normalized_input_sha256"]:
        raise ValueError("as-of runner inputs differ from bundle hashes")
    summary = summarize_asof_run(result)
    root = Path(directory)
    if _file_bytes(root / "manifest.json") != manifest_bytes:
        raise ValueError("as-of bundle manifest changed during run")
    for name, expected in manifest["files"].items():
        if _file_spec(root / name) != expected:
            raise ValueError(f"as-of bundle file changed during run: {name}")
    if _file_spec(entrypoint) != entry_before or _file_spec(shared) != shared_before:
        raise ValueError("as-of bundle entrypoint or shared helpers changed during run")
    if _file_spec(protocol) != protocol_before:
        raise ValueError("as-of bundle protocol changed during run")
    return {"status": "UNKNOWN", "outcome": "completed_unadmitted", "bundle_format": FORMAT,
            "bundle_manifest_sha256": sha256(manifest_bytes).hexdigest(),
            "entrypoint_file_sha256": entry_before["sha256"],
            "bundle_protocol_sha256": protocol_before["sha256"],
            "shared_bundle_helpers_sha256": shared_before["sha256"], "pyarrow_version": version("pyarrow"),
            "kind_is_unauthenticated_caller_declaration": True, "research_receipt": summary,
            "limitations": "No proof of source rights, PIT, transformation, adjustment coherence or runtime authenticity."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "run"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    lexical_root, lexical_output = Path(os.path.abspath(args.directory)), Path(os.path.abspath(args.output))
    resolved_root, resolved_output = args.directory.resolve(), args.output.resolve()
    if (lexical_root == lexical_output or lexical_root in lexical_output.parents
            or resolved_root == resolved_output or resolved_root in resolved_output.parents):
        raise ValueError("receipt output must be outside the bundle tree")
    with args.output.open("xb") as output:
        try:
            if args.command == "inspect":
                _, _, manifest, original = read_asof_bundle(args.directory)
                if _file_bytes(args.directory / "manifest.json") != original:
                    raise ValueError("as-of bundle manifest changed during inspection")
                receipt = {"status": "UNKNOWN", "outcome": "inspected_not_admitted", "kind": manifest["kind"],
                           "bundle_format": FORMAT, "bundle_manifest_sha256": sha256(original).hexdigest(),
                           "limitations": "Caller origin, transformation, rights and PIT remain unverified."}
            else:
                receipt = _run(args.directory)
            failed = False
        except Exception as exc:
            receipt = {"status": "UNKNOWN", "outcome": "failed", "failure": type(exc).__name__,
                       "reason": str(exc)[:500], "bundle_format": FORMAT}
            failed = True
        output.write(_json_bytes(receipt))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
