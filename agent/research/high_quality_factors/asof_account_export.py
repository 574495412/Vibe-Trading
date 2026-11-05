"""Explicit, local, NOT_ADMITTED export of a version-aware research run.

This is an opt-in Python interface. Orders, traces and event terms can contain
source-derived prices or identities; storage, use and redistribution remain
subject to the source's actual rights. No original source files are exported.
"""
from __future__ import annotations

from dataclasses import asdict
import os
from pathlib import Path

import pandas as pd
import pyarrow

from research.high_quality_factors.asof_input_bundle import _origin_valid, read_asof_bundle
from research.high_quality_factors.asof_research_runner import AsOfResearchRun, summarize_asof_run
from research.high_quality_factors.input_bundle import SHA_RE, SOURCE_RE, _file_bytes, _file_spec, _json_bytes, _load_json, _write_new
from research.high_quality_factors.research_runner import REQUIRED_UNVERIFIED, _frame_hash, _json_hash

_LABELS = ("candidate", "benchmark")
_ACCOUNT_FRAMES = ("daily", "positions", "orders", "events", "stock_receivables")
_OTHER_FRAMES = {
    "scores.parquet": "scores", "membership_reasons.parquet": "membership_reasons",
    "execution_open.parquet": "execution_open", "execution_allowed.parquet": "execution_allowed",
    "tradability_reasons.parquet": "tradability_reasons", "asof_scores.parquet": "asof.scores",
    "asof_reasons.parquet": "asof.reasons", "asof_observations.parquet": "asof.observations",
}
_FRAMES = {f"{label}_{name}.parquet": f"{label}.{name}" for label in _LABELS for name in _ACCOUNT_FRAMES} | _OTHER_FRAMES
_JSON = {f"{label}_selections.json": f"{label}.selections" for label in _LABELS} | {
    f"{label}_{suffix}.json": f"{label}.{hash_suffix}"
    for label in _LABELS for suffix, hash_suffix in (
        ("ledger_audit", "arithmetic_audit"), ("order_audit", "strategy_audit"),
        ("path_diagnostics", "path_diagnostics"))
} | {"signal_dates.json": "signal_dates", "signal_audit.json": "asof.signal_audit",
     "membership_audit.json": "asof.membership_audit", "evaluation.json": "evaluation"}
_FILES = set(_FRAMES) | set(_JSON) | {"research_receipt.json", "input_provenance.json"}
_OUTPUT_KEYS = set(_FRAMES.values()) | set(_JSON.values())
_METADATA = ("status", "evidence_tier", "input_sha256", "code_sha256", "protocol_sha256", "runtime",
             "calendar_receipt", "output_sha256", "unverified_evidence")
_RECEIPT_KEYS = set(_METADATA) | {"metadata_sha256", "signal_audit", "membership_audit", "candidate_order_audit",
                                 "benchmark_order_audit", "candidate_ledger_audit", "benchmark_ledger_audit", "limitations"}
_EVALUATION_KEYS = {"status", "reasons", "candidate", "benchmark", "total_excess", "annual_excess", "passing_years",
                    "calendar_receipt", "numeric_status", "numeric_reasons"}
_ACCOUNT_STATS_KEYS = {"total_return", "annual_returns", "max_drawdown", "fees", "executed_orders", "traded_notional"}
_LIMITATIONS = ["Original source files are not included; rights and source-to-panel transformation are unverified.",
                "Output prices, dates, identities and events may be subject to source rights.",
                "Fee-before same-path contribution is not a zero-fee counterfactual.",
                "Checksums are not signatures, admission, profitability, paper or live evidence."]
_RUN_LIMITATIONS = ("Synthetic declaration, source history, publication, adjustment coherence, fills and economic "
                    "admission remain unverified; file hashes do not bind imported code to runtime.")
_PROVENANCE_KEYS = {"status", "bundle_manifest_sha256", "kind", "origin", "source_file_fingerprints",
                    "normalized_input_sha256", "limitations"}
_UNKNOWN_PROVENANCE = "No original input bundle was supplied; source bytes are not bound."
_RECORDED_PROVENANCE = "Source-to-panel transformation, origin, rights and PIT are not verified."


def _frame(run, name):
    if name.startswith("asof."):
        return getattr(run.asof, name.split(".")[1])
    if "." in name:
        label, field = name.split(".")
        return getattr(getattr(run, label), field)
    return getattr(run, name)


def _json_value(run, name):
    if name == "signal_dates":
        return [pd.Timestamp(day).isoformat() for day in run.signal_dates]
    if name == "asof.signal_audit":
        return run.signal_audit
    if name == "asof.membership_audit":
        return run.membership_audit
    if name == "evaluation":
        return asdict(run.evaluation)
    label, field = name.split(".")
    if field == "selections":
        return [{"date": pd.Timestamp(day).isoformat(), "ids": list(ids) if ids is not None else None}
                for day, ids in sorted(getattr(run, label).selections.items())]
    if field == "arithmetic_audit":
        return getattr(run, f"{label}_ledger")
    if field == "strategy_audit":
        return getattr(run, f"{label}_orders")
    if field == "path_diagnostics":
        return getattr(run, f"{label}_path")
    raise ValueError("unknown output")


def _provenance(run, bundle):
    if bundle is None:
        return {"status": "UNKNOWN", "bundle_manifest_sha256": None, "kind": None, "origin": None,
                "source_file_fingerprints": {}, "normalized_input_sha256": run.input_sha256,
                "limitations": _UNKNOWN_PROVENANCE}, None
    _, _, manifest, original = read_asof_bundle(bundle)
    if manifest["normalized_input_sha256"] != run.input_sha256:
        raise ValueError("input bundle does not match run inputs")
    from hashlib import sha256
    provenance = {"status": "RECORDED_BYTES_ONLY_NOT_ADMITTED", "bundle_manifest_sha256": sha256(original).hexdigest(),
                  "kind": manifest["kind"], "origin": manifest["origin"],
                  "source_file_fingerprints": {name: spec for name, spec in manifest["files"].items()
                                               if name.startswith("sources/")},
                  "normalized_input_sha256": run.input_sha256,
                  "limitations": _RECORDED_PROVENANCE}
    return provenance, original


def _outside_bundle(destination, bundle):
    if bundle is None:
        return
    lexical_root = Path(os.path.abspath(bundle))
    lexical_target = Path(os.path.abspath(destination))
    real_root, real_target = Path(bundle).resolve(), Path(destination).resolve()
    if (lexical_root == lexical_target or lexical_root in lexical_target.parents
            or real_root == real_target or real_root in real_target.parents):
        raise ValueError("export destination must be outside input bundle")


def export_asof_run(run, destination, *, source_bundle=None):
    """Export a completed UNKNOWN run into a new exclusive local directory.

    The optional v2 bundle is rechecked and must bind the same normalized
    inputs; its original files are not exported. A failure after directory
    creation leaves an incomplete directory without a completion manifest.
    """
    if not isinstance(run, AsOfResearchRun) or run.evaluation.status != "UNKNOWN":
        raise ValueError("a completed unadmitted AsOfResearchRun is required")
    if set(run.output_sha256) != _OUTPUT_KEYS:
        raise ValueError("as-of export does not cover every output hash")
    initial = summarize_asof_run(run)
    provenance, source_manifest = _provenance(run, source_bundle)
    target = Path(destination)
    _outside_bundle(target, source_bundle)
    entrypoint, protocol = Path(__file__).resolve(), Path(__file__).with_name("ASOF_ACCOUNT_EXPORT.md").resolve()
    entry_before, protocol_before = _file_spec(entrypoint), _file_spec(protocol)
    os.mkdir(target, mode=0o700)
    for filename, key in _FRAMES.items():
        frame = _frame(run, key)
        path = target / filename
        with path.open("xb") as stream:
            frame.to_parquet(stream, engine="pyarrow", index=None)
            stream.flush()
            os.fsync(stream.fileno())
        if _frame_hash(pd.read_parquet(path, engine="pyarrow")) != run.output_sha256[key]:
            raise ValueError(f"as-of export normalized frame mismatch: {key}")
    for filename, key in _JSON.items():
        value = _json_value(run, key)
        if _json_hash(value) != run.output_sha256[key]:
            raise ValueError(f"as-of export normalized JSON mismatch: {key}")
        _write_new(target / filename, _json_bytes(value))
    _write_new(target / "research_receipt.json", _json_bytes(initial))
    _write_new(target / "input_provenance.json", _json_bytes(provenance))
    if summarize_asof_run(run) != initial:
        raise ValueError("as-of run changed during export")
    if _file_spec(entrypoint) != entry_before or _file_spec(protocol) != protocol_before:
        raise ValueError("as-of export code or protocol changed during export")
    if source_bundle is not None:
        current, original = _provenance(run, source_bundle)
        if current != provenance or original != source_manifest:
            raise ValueError("input bundle changed during export")
    files = {name: _file_spec(target / name) for name in sorted(_FILES)}
    if any(_file_spec(target / name) != expected for name, expected in files.items()):
        raise ValueError("as-of export file changed during finalization")
    manifest = {"status": "COMPLETE_DESCRIPTIVE_ASOF_EXPORT_NOT_ADMITTED", "format_version": 1,
                "files": files, "export_code_sha256": entry_before["sha256"],
                "export_protocol_sha256": protocol_before["sha256"], "pyarrow_version": pyarrow.__version__,
                "metadata_sha256": initial["metadata_sha256"], "research_receipt_sha256": _json_hash(initial),
                "limitations": _LIMITATIONS}
    _write_new(target / "manifest.json", _json_bytes(manifest))
    return manifest


def verify_asof_export(directory, *, source_bundle=None):
    """Verify local exported bytes and normalized hashes, without admitting data."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("export must be a non-symlink directory")
    manifest_bytes = _file_bytes(root / "manifest.json")
    manifest = _load_json(manifest_bytes)
    if (not isinstance(manifest, dict) or manifest.get("status") != "COMPLETE_DESCRIPTIVE_ASOF_EXPORT_NOT_ADMITTED"
            or type(manifest.get("format_version")) is not int or manifest["format_version"] != 1
            or not isinstance(manifest.get("files"), dict)
            or set(manifest) != {"status", "format_version", "files", "export_code_sha256", "export_protocol_sha256",
                                 "pyarrow_version", "metadata_sha256", "research_receipt_sha256", "limitations"}
            or manifest.get("limitations") != _LIMITATIONS
            or set(manifest["files"]) != _FILES or {p.name for p in root.iterdir()} != _FILES | {"manifest.json"}):
        raise ValueError("invalid as-of export manifest or file set")
    for name, spec in manifest["files"].items():
        if _file_spec(root / name) != spec:
            raise ValueError(f"as-of export file mismatch: {name}")
    receipt = _load_json(_file_bytes(root / "research_receipt.json"))
    if (not isinstance(receipt, dict) or receipt.get("status") != "UNKNOWN"
            or set(receipt) != _RECEIPT_KEYS
            or receipt.get("evidence_tier") != "synthetic_or_unadmitted_research_only"
            or receipt.get("unverified_evidence") != list(REQUIRED_UNVERIFIED)
            or receipt.get("limitations") != _RUN_LIMITATIONS
            or any(name not in receipt for name in _METADATA)
            or _json_hash(receipt) != manifest.get("research_receipt_sha256")
            or _json_hash({name: receipt[name] for name in _METADATA}) != receipt.get("metadata_sha256")
            or receipt["metadata_sha256"] != manifest.get("metadata_sha256")):
        raise ValueError("as-of research receipt mismatch")
    hashes = receipt["output_sha256"]
    if not isinstance(hashes, dict) or set(hashes) != _OUTPUT_KEYS:
        raise ValueError("as-of export does not cover every output hash")
    for filename, key in _FRAMES.items():
        if _frame_hash(pd.read_parquet(root / filename, engine="pyarrow")) != hashes.get(key):
            raise ValueError(f"as-of export normalized frame mismatch: {key}")
    for filename, key in _JSON.items():
        value = _load_json(_file_bytes(root / filename))
        if _json_hash(value) != hashes.get(key):
            raise ValueError(f"as-of export normalized JSON mismatch: {key}")
        if key == "evaluation" and (not isinstance(value, dict) or value.get("status") != "UNKNOWN"
                                    or set(value) != _EVALUATION_KEYS
                                    or value.get("numeric_status") not in {"PASS", "FAIL", "UNKNOWN"}
                                    or any(stats is not None and (not isinstance(stats, dict)
                                                                  or set(stats) != _ACCOUNT_STATS_KEYS)
                                           for stats in (value.get("candidate"), value.get("benchmark")))):
            raise ValueError("as-of evaluation must remain UNKNOWN")
    for field, key in (("signal_audit", "asof.signal_audit"), ("membership_audit", "asof.membership_audit"),
                       ("candidate_order_audit", "candidate.strategy_audit"),
                       ("benchmark_order_audit", "benchmark.strategy_audit"),
                       ("candidate_ledger_audit", "candidate.arithmetic_audit"),
                       ("benchmark_ledger_audit", "benchmark.arithmetic_audit")):
        if _json_hash(receipt.get(field)) != hashes.get(key):
            raise ValueError(f"as-of receipt audit mismatch: {field}")
    audit_limits = {
        "membership_audit": {"source_completeness": "unknown", "availability_timestamps": "unverified",
                             "calendar_completeness": "unknown"},
        "signal_audit": {"source_completeness": "unknown", "publication_times": "unverified",
                         "adjustment_coherence": "unverified", "account_performance": "not_evaluated"},
        "candidate_ledger_audit": {"source_completeness": "unknown", "execution_realism": "unknown"},
        "benchmark_ledger_audit": {"source_completeness": "unknown", "execution_realism": "unknown"},
        "candidate_order_audit": {"source_completeness": "unknown", "calendar_completeness": "unknown",
                                  "ledger_arithmetic": "requires_separate_audit", "fill_realism": "unknown",
                                  "signal_conformance": "requires_separate_audit"},
        "benchmark_order_audit": {"source_completeness": "unknown", "calendar_completeness": "unknown",
                                  "ledger_arithmetic": "requires_separate_audit", "fill_realism": "unknown",
                                  "signal_conformance": "requires_separate_audit"},
    }
    for field, required in audit_limits.items():
        audit = receipt.get(field)
        if not isinstance(audit, dict) or any(audit.get(name) != value for name, value in required.items()):
            raise ValueError(f"as-of receipt unverified evidence altered: {field}")
    provenance = _load_json(_file_bytes(root / "input_provenance.json"))
    if (not isinstance(provenance, dict) or set(provenance) != _PROVENANCE_KEYS
            or provenance.get("normalized_input_sha256") != receipt["input_sha256"]):
        raise ValueError("as-of input provenance mismatch")
    if provenance["status"] == "UNKNOWN":
        if (provenance["bundle_manifest_sha256"] is not None or provenance["kind"] is not None
                or provenance["origin"] is not None or provenance["source_file_fingerprints"] != {}
                or provenance["limitations"] != _UNKNOWN_PROVENANCE):
            raise ValueError("invalid unknown provenance")
    elif provenance["status"] == "RECORDED_BYTES_ONLY_NOT_ADMITTED":
        sources = provenance["source_file_fingerprints"]
        if (not isinstance(provenance["bundle_manifest_sha256"], str)
                or not SHA_RE.fullmatch(provenance["bundle_manifest_sha256"])
                or provenance["kind"] not in {"synthetic", "unadmitted_real"} or not _origin_valid(provenance["origin"])
                or provenance["limitations"] != _RECORDED_PROVENANCE or not isinstance(sources, dict) or not sources):
            raise ValueError("invalid recorded provenance")
        names = sorted(name for name in sources if isinstance(name, str) and SOURCE_RE.fullmatch(name))
        if (set(names) != set(sources) or names != [f"sources/{i:04d}.bin" for i in range(len(names))]
                or any(not isinstance(spec, dict) or set(spec) != {"sha256", "bytes"}
                       or not isinstance(spec["sha256"], str) or not SHA_RE.fullmatch(spec["sha256"])
                       or isinstance(spec["bytes"], bool) or not isinstance(spec["bytes"], int) or spec["bytes"] < 0
                       for spec in sources.values())):
            raise ValueError("invalid recorded source fingerprints")
    else:
        raise ValueError("invalid provenance status")
    source_status = "NOT_CHECKED"
    if source_bundle is not None:
        _, _, actual, manifest_original = read_asof_bundle(source_bundle)
        from hashlib import sha256
        if (provenance.get("status") != "RECORDED_BYTES_ONLY_NOT_ADMITTED"
                or provenance.get("bundle_manifest_sha256") != sha256(manifest_original).hexdigest()
                or actual["normalized_input_sha256"] != receipt["input_sha256"]
                or provenance.get("source_file_fingerprints") != {name: spec for name, spec in actual["files"].items()
                                                                  if name.startswith("sources/")}
                or provenance.get("origin") != actual["origin"] or provenance.get("kind") != actual["kind"]):
            raise ValueError("as-of original input bundle mismatch")
        source_status = "MATCHED_BYTES_ONLY_NOT_ADMITTED"
    for name, spec in manifest["files"].items():
        if _file_spec(root / name) != spec:
            raise ValueError(f"as-of export changed during verification: {name}")
    if _file_bytes(root / "manifest.json") != manifest_bytes:
        raise ValueError("as-of export manifest changed during verification")
    return {"status": "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED", "files": len(_FILES),
            "source_bundle": source_status, "metadata_sha256": manifest["metadata_sha256"],
            "limitations": _LIMITATIONS}
