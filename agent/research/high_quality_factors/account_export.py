"""Explicitly export already-generated research outputs, not full input panels.

An export identifies bytes and verifies round trips. It is not a signature,
authenticated source attestation, broker record, admission or economic pass.
Orders contain execution prices and events contain source-derived terms; their
use or redistribution remains subject to the applicable data rights.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import pyarrow

from research.high_quality_factors.research_runner import (
    ResearchRun, _code_hash, _frame_hash, _json_hash, _protocol_hash,
    summarize_research_run,
)

_FRAMES = ("daily", "positions", "orders", "events", "stock_receivables")
_LABELS = ("candidate", "benchmark")
_FILES = ({f"{label}_{name}.parquet" for label in _LABELS for name in _FRAMES}
          | {f"{label}_path_diagnostics.json" for label in _LABELS}
          | {f"{label}_selections.json" for label in _LABELS} | {"research_receipt.json"})


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _source_check(run: ResearchRun) -> dict:
    if not isinstance(run, ResearchRun):
        raise ValueError("an existing ResearchRun is required")
    if _code_hash() != run.code_sha256 or _protocol_hash() != run.protocol_sha256:
        raise ValueError("research code or protocol has changed since the run")
    return summarize_research_run(run)


def _write_bytes(path: Path, data: bytes) -> None:
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _write_json(path: Path, value) -> None:
    _write_bytes(path, (json.dumps(value, sort_keys=True, ensure_ascii=True,
                                   allow_nan=False, separators=(",", ":")) + "\n").encode())


def _selection_rows(account) -> list[dict]:
    return [{"date": pd.Timestamp(date).isoformat(),
             "ids": list(selected) if selected is not None else None}
            for date, selected in sorted(account.selections.items())]


def export_research_run(run: ResearchRun, destination: str | Path) -> dict:
    """Write an explicit local export into a new, exclusively created directory.

    The parent directory must already exist and the destination must not.
    Complete input panels are not written, but orders and events can contain
    execution prices and corporate-action terms derived from third-party data.
    A failure
    after directory creation may leave an incomplete directory, without a
    completion manifest; the caller must inspect it before removal/retry.
    The caller is responsible for storing the original, licensed input files
    separately if reproducibility is required. No authenticity or source
    completeness follows from this local record.
    """
    initial_receipt = _source_check(run)
    exporter_hash = _sha(Path(__file__).resolve())
    destination = Path(destination)
    if not destination.name or not destination.parent.is_dir():
        raise ValueError("destination must name a new directory under an existing parent")
    try:
        os.mkdir(destination, mode=0o700)
    except FileExistsError as exc:
        raise ValueError("destination already exists; refusing to overwrite") from exc
    # No completion marker is created until all artifacts have been checked.
    for label in _LABELS:
        account = getattr(run, label)
        for name in _FRAMES:
            path = destination / f"{label}_{name}.parquet"
            frame = getattr(account, name)
            with path.open("xb") as f:
                # pandas metadata preserves RangeIndex identity; non-range
                # indexes (including the session calendar) are stored.
                frame.to_parquet(f, engine="pyarrow", index=None)
                f.flush()
                os.fsync(f.fileno())
            restored = pd.read_parquet(path, engine="pyarrow")
            if _frame_hash(restored) != run.output_sha256[f"{label}.{name}"]:
                raise ValueError(f"exported {label}.{name} failed normalized round trip")
        selections = _selection_rows(account)
        if _json_hash(selections) != run.output_sha256[f"{label}.selections"]:
            raise ValueError(f"{label} selections changed")
        _write_json(destination / f"{label}_selections.json", selections)
        diagnostic = getattr(run, f"{label}_path_diagnostics")
        if _json_hash(diagnostic) != run.output_sha256[f"{label}.path_diagnostics"]:
            raise ValueError(f"{label} diagnostics changed")
        _write_json(destination / f"{label}_path_diagnostics.json", diagnostic)

    _write_json(destination / "research_receipt.json", initial_receipt)
    if _source_check(run) != initial_receipt or _sha(Path(__file__).resolve()) != exporter_hash:
        raise ValueError("research metadata, outputs or export code changed during export")
    files = {name: {"sha256": _sha(destination / name), "bytes": (destination / name).stat().st_size}
             for name in sorted(_FILES)}
    if any(_sha(destination / name) != spec["sha256"] for name, spec in files.items()):
        raise ValueError("exported bytes changed while finalizing")
    manifest = {"status": "COMPLETE_DESCRIPTIVE_EXPORT_NOT_ADMITTED", "format_version": 1,
                "files": files, "export_code_sha256": exporter_hash,
                "pyarrow_version": pyarrow.__version__,
                "research_receipt_sha256": initial_receipt["receipt_sha256"],
                "limitations": ["No complete input panels are included; order prices and event terms can contain source-derived data and remain subject to applicable rights.",
                                "Scores, membership and tradability reason panels, and execution-open/allowed panels are not exported. Selection records contain dates, but signal dates are not independently exported or checked against their receipt hash.",
                                "Hashes are not signatures or proof of data authenticity, completeness or historical availability.",
                                "An export is not evidence of independent audit, economic passage, broker execution or deployment."]}
    _write_json(destination / "manifest.json", manifest)
    return manifest


def verify_research_export(destination: str | Path) -> dict:
    """Recheck included outputs only; omitted panels and authenticity are unverified."""
    destination = Path(destination)
    manifest_path = destination / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ValueError("missing regular-file completion manifest")
    manifest = json.loads(manifest_path.read_text())
    if (manifest.get("status") != "COMPLETE_DESCRIPTIVE_EXPORT_NOT_ADMITTED"
            or manifest.get("format_version") != 1 or set(manifest.get("files", {})) != _FILES):
        raise ValueError("unexpected manifest status, version or file set")
    for name, spec in manifest["files"].items():
        path = destination / name
        if (not path.is_file() or path.is_symlink() or path.stat().st_size != spec.get("bytes")
                or _sha(path) != spec.get("sha256")):
            raise ValueError(f"exported bytes differ or are missing: {name}")
    receipt = json.loads((destination / "research_receipt.json").read_text())
    receipt_digest = receipt.pop("receipt_sha256", None)
    if receipt_digest != _json_hash(receipt) or receipt_digest != manifest.get("research_receipt_sha256"):
        raise ValueError("research receipt checksum mismatch")
    output_hashes = receipt.get("output_sha256_normalized", {})
    for label in _LABELS:
        for name in _FRAMES:
            frame = pd.read_parquet(destination / f"{label}_{name}.parquet", engine="pyarrow")
            if _frame_hash(frame) != output_hashes.get(f"{label}.{name}"):
                raise ValueError(f"normalized output mismatch: {label}.{name}")
        for name, digest_name in (("selections", "selections"), ("path_diagnostics", "path_diagnostics")):
            value = json.loads((destination / f"{label}_{name}.json").read_text())
            if _json_hash(value) != output_hashes.get(f"{label}.{digest_name}"):
                raise ValueError(f"normalized output mismatch: {label}.{name}")
    return {"status": "VERIFIED_LOCAL_BYTES_ONLY", "files": len(manifest["files"]),
            "research_receipt_sha256": receipt_digest,
            "limitations": manifest["limitations"]}
