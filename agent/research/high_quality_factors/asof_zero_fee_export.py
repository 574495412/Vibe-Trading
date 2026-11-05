"""Optional local export of a NOT_ADMITTED zero-model-cost comparison.

The output contains source-derived prices, dates, identities and action terms.
Use and redistribution remain subject to actual source rights. Hashes are not
signatures or proof of source provenance, execution or economic performance.
"""

from dataclasses import asdict
from math import isfinite
from numbers import Real
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow

from research.high_quality_factors.asof_account_export import (
    _outside_bundle, _provenance, _RECORDED_PROVENANCE, _UNKNOWN_PROVENANCE, _OUTPUT_KEYS as _NET_OUTPUT_KEYS,
    _EVALUATION_KEYS, _ACCOUNT_STATS_KEYS, _METADATA as _NET_METADATA, _RECEIPT_KEYS as _NET_RECEIPT_KEYS,
    _RUN_LIMITATIONS,
)
from research.high_quality_factors.asof_input_bundle import _origin_valid
from research.high_quality_factors.asof_research_runner import summarize_asof_run
from research.high_quality_factors.asof_zero_fee_comparison import (
    LIMITATIONS, SCENARIO, ZeroFeeComparison, _selections, summarize_zero_fee_comparison,
)
from research.high_quality_factors.input_bundle import (
    SHA_RE, SOURCE_RE, _file_bytes, _file_spec, _json_bytes, _load_json, _write_new,
)
from research.high_quality_factors.research_runner import _frame_hash, _json_hash
from research.high_quality_factors.research_runner import REQUIRED_UNVERIFIED


_LABELS = ("candidate", "benchmark")
_ACCOUNT_FRAMES = ("daily", "positions", "orders", "events", "stock_receivables")
_FRAMES = {f"zero_{label}_{field}.parquet": f"zero_{label}.{field}"
           for label in _LABELS for field in _ACCOUNT_FRAMES}
_JSON = {f"zero_{label}_{field}.json": f"zero_{label}.{field}"
         for label in _LABELS for field in ("selections", "ledger_audit", "order_audit", "path_diagnostics")}
_JSON.update({"comparison.json": "comparison", "net_evaluation.json": "net.evaluation",
              "net_research_receipt.json": "net.research_receipt"})
_FILES = set(_FRAMES) | set(_JSON) | {"comparison_receipt.json", "input_provenance.json"}
_OUTPUT_KEYS = set(_FRAMES.values()) | set(_JSON.values())
_METADATA = ("status", "scenario", "net_metadata_sha256", "net_receipt_sha256", "net_input_sha256",
             "net_code_sha256", "net_output_sha256", "source_sha256", "protocol_sha256", "output_sha256", "limitations")
_RECEIPT_KEYS = set(_METADATA) | {"metadata_sha256", "comparison", "candidate_ledger_audit", "benchmark_ledger_audit",
                                 "candidate_order_audit", "benchmark_order_audit"}
_PROVENANCE_KEYS = {"status", "bundle_manifest_sha256", "kind", "origin", "source_file_fingerprints",
                    "normalized_input_sha256", "limitations"}
_EXPORT_LIMITATIONS = ["Original source files are not included; rights and source-to-panel transformation are unverified.",
                       "Exported prices, dates, identities and events may be subject to source rights.",
                       "Zero-model-cost replay is hypothetical; net gate and source admission remain UNKNOWN.",
                       "Net annual results before 2022 are not independently verified without the net account export.",
                       "Checksums are not signatures, source authentication, execution or profitability evidence."]
_STATUS = "COMPLETE_ZERO_FEE_COMPARISON_NOT_ADMITTED"
_NET_AUDIT_LIMITS = {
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
_PERIOD_FIELDS = {"net_candidate", "net_benchmark", "zero_fee_candidate", "zero_fee_benchmark",
                  "net_excess", "zero_fee_excess", "candidate_zero_minus_net", "benchmark_zero_minus_net", "status"}


def _valid_period(value):
    if not isinstance(value, dict) or set(value) != _PERIOD_FIELDS:
        return False
    primary = ("net_candidate", "net_benchmark", "zero_fee_candidate", "zero_fee_benchmark")
    for key in _PERIOD_FIELDS - {"status"}:
        number = value[key]
        if number is not None and (isinstance(number, bool) or not isinstance(number, (int, float)) or not isfinite(number)):
            return False
    available = all(value[key] is not None for key in primary)
    if value["status"] != ("AVAILABLE" if available else "UNKNOWN"):
        return False
    for out, left, right in (("net_excess", "net_candidate", "net_benchmark"),
                             ("zero_fee_excess", "zero_fee_candidate", "zero_fee_benchmark"),
                             ("candidate_zero_minus_net", "zero_fee_candidate", "net_candidate"),
                             ("benchmark_zero_minus_net", "zero_fee_benchmark", "net_benchmark")):
        expected = None if value[left] is None or value[right] is None else value[left] - value[right]
        if expected is not None and not isfinite(expected):
            expected = None
        if value[out] != expected:
            return False
    return True


def _zero_return(daily, year=None):
    idx = daily.index
    if (not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or idx.hasnans or not idx.is_unique
            or not idx.is_monotonic_increasing or "nav" not in daily):
        raise ValueError("invalid zero-fee daily account")
    local = idx.tz_convert("America/New_York").year
    mask = ((local >= 2022) & (local <= 2025)) if year is None else (local == year)
    rows = [i for i, flag in enumerate(mask) if flag]
    if not rows or rows[0] == 0:
        return None
    start, end = daily.nav.iloc[rows[0] - 1], daily.nav.iloc[rows[-1]]
    if (isinstance(start, (bool, np.bool_)) or isinstance(end, (bool, np.bool_)) or not isinstance(start, Real)
            or not isinstance(end, Real) or not isfinite(start) or not isfinite(end)
            or start <= 0 or end < 0):
        return None
    value = float(end / start - 1.0)
    return value if isfinite(value) else None


def _frame(value, key):
    label, field = key.split(".")
    return getattr(getattr(value, label.removeprefix("zero_")), field)


def _json_value(value, key):
    if key == "comparison":
        return value.comparison
    if key == "net.evaluation":
        return asdict(value.net_run.evaluation)
    if key == "net.research_receipt":
        return summarize_asof_run(value.net_run)
    label, field = key.split(".")
    label = label.removeprefix("zero_")
    if field == "selections":
        return _selections(getattr(value, label))
    suffix = {"ledger_audit": "ledger", "order_audit": "orders", "path_diagnostics": "path"}[field]
    return getattr(value, f"{label}_{suffix}")


def export_zero_fee_comparison(value, destination, *, source_bundle=None):
    """Create a new, opt-in local export; source data bytes are not copied."""
    if not isinstance(value, ZeroFeeComparison):
        raise ValueError("expected a ZeroFeeComparison")
    initial = summarize_zero_fee_comparison(value)
    if set(value.output_sha256) != _OUTPUT_KEYS:
        raise ValueError("zero-fee export does not cover every output hash")
    provenance, source_original = _provenance(value.net_run, source_bundle)
    target = Path(destination)
    _outside_bundle(target, source_bundle)
    entrypoint = Path(__file__).resolve()
    protocol = Path(__file__).with_name("ASOF_ZERO_FEE_COMPARISON.md").resolve()
    entry_before, protocol_before = _file_spec(entrypoint), _file_spec(protocol)
    os.mkdir(target, mode=0o700)
    for filename, key in _FRAMES.items():
        path = target / filename
        with path.open("xb") as stream:
            _frame(value, key).to_parquet(stream, engine="pyarrow", index=None)
            stream.flush()
            os.fsync(stream.fileno())
        if _frame_hash(pd.read_parquet(path, engine="pyarrow")) != value.output_sha256[key]:
            raise ValueError(f"zero-fee normalized frame mismatch: {key}")
    for filename, key in _JSON.items():
        item = _json_value(value, key)
        if _json_hash(item) != value.output_sha256[key]:
            raise ValueError(f"zero-fee normalized JSON mismatch: {key}")
        _write_new(target / filename, _json_bytes(item))
    _write_new(target / "comparison_receipt.json", _json_bytes(initial))
    _write_new(target / "input_provenance.json", _json_bytes(provenance))
    if (summarize_zero_fee_comparison(value) != initial or _file_spec(entrypoint) != entry_before
            or _file_spec(protocol) != protocol_before):
        raise ValueError("zero-fee comparison, export code or protocol changed during export")
    if source_bundle is not None:
        final_provenance, final_original = _provenance(value.net_run, source_bundle)
        if final_provenance != provenance or final_original != source_original:
            raise ValueError("source bundle changed during export")
    files = {name: _file_spec(target / name) for name in sorted(_FILES)}
    if any(_file_spec(target / name) != spec for name, spec in files.items()):
        raise ValueError("zero-fee export file changed during finalization")
    manifest = {"status": _STATUS, "format_version": 1, "files": files,
                "export_code_sha256": entry_before["sha256"], "export_protocol_sha256": protocol_before["sha256"],
                "pyarrow_version": pyarrow.__version__,
                "metadata_sha256": initial["metadata_sha256"],
                "receipt_sha256": _json_hash(initial), "limitations": _EXPORT_LIMITATIONS}
    _write_new(target / "manifest.json", _json_bytes(manifest))
    return manifest


def verify_zero_fee_export(directory, *, source_bundle=None):
    """Verify local file and normalized hashes without authenticating origin."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("zero-fee export must be a non-symlink directory")
    manifest_original = _file_bytes(root / "manifest.json")
    manifest = _load_json(manifest_original)
    if (not isinstance(manifest, dict) or manifest.get("status") != _STATUS
            or type(manifest.get("format_version")) is not int or manifest["format_version"] != 1
            or manifest.get("limitations") != _EXPORT_LIMITATIONS or not isinstance(manifest.get("files"), dict)
            or set(manifest) != {"status", "format_version", "files", "export_code_sha256", "export_protocol_sha256", "pyarrow_version",
                                 "metadata_sha256", "receipt_sha256", "limitations"}
            or any(not isinstance(manifest.get(key), str) or not SHA_RE.fullmatch(manifest[key])
                   for key in ("export_code_sha256", "export_protocol_sha256", "metadata_sha256", "receipt_sha256"))
            or set(manifest["files"]) != _FILES or {p.name for p in root.iterdir()} != _FILES | {"manifest.json"}):
        raise ValueError("invalid zero-fee export manifest or files")
    for filename, spec in manifest["files"].items():
        if _file_spec(root / filename) != spec:
            raise ValueError(f"zero-fee export file mismatch: {filename}")
    receipt = _load_json(_file_bytes(root / "comparison_receipt.json"))
    if (not isinstance(receipt, dict) or set(receipt) != _RECEIPT_KEYS
            or receipt.get("status") != "NOT_ADMITTED" or receipt.get("scenario") != SCENARIO
            or receipt.get("limitations") != LIMITATIONS or _json_hash(receipt) != manifest["receipt_sha256"]
            or _json_hash({key: receipt[key] for key in _METADATA}) != receipt.get("metadata_sha256")
            or receipt["metadata_sha256"] != manifest["metadata_sha256"]):
        raise ValueError("zero-fee comparison receipt mismatch")
    hashes = receipt["output_sha256"]
    if not isinstance(hashes, dict) or set(hashes) != _OUTPUT_KEYS:
        raise ValueError("zero-fee export does not cover every output hash")
    for name in ("net_metadata_sha256", "net_receipt_sha256"):
        if not isinstance(receipt[name], str) or not SHA_RE.fullmatch(receipt[name]):
            raise ValueError("invalid net-run hash")
    if (not isinstance(receipt["net_output_sha256"], dict)
            or set(receipt["net_output_sha256"]) != _NET_OUTPUT_KEYS
            or any(not isinstance(value, str) or not SHA_RE.fullmatch(value)
                   for value in receipt["net_output_sha256"].values())
            or not isinstance(receipt["net_input_sha256"], dict)
            or not isinstance(receipt["net_code_sha256"], dict)):
        raise ValueError("invalid linked net-run hashes")
    if hashes["net.evaluation"] != receipt["net_output_sha256"].get("evaluation"):
        raise ValueError("linked net evaluation hash mismatch")
    daily_accounts = {}
    for filename, key in _FRAMES.items():
        frame = pd.read_parquet(root / filename, engine="pyarrow")
        if _frame_hash(frame) != hashes[key]:
            raise ValueError(f"zero-fee normalized frame mismatch: {key}")
        if filename.endswith("_orders.parquet") or filename.endswith("_daily.parquet"):
            fee_field = "fee" if filename.endswith("_orders.parquet") else "fees"
            if fee_field not in frame:
                raise ValueError("zero-fee ledger lacks numeric fee field")
            series = frame[fee_field]
            if (not frame.empty and (not pd.api.types.is_numeric_dtype(series.dtype)
                    or pd.api.types.is_bool_dtype(series.dtype) or pd.api.types.is_complex_dtype(series.dtype))):
                raise ValueError("zero-fee ledger lacks numeric fee field")
            if series.isna().any() or not series.eq(0).all():
                raise ValueError("counterfactual ledger must have zero modeled fees")
        if key.endswith(".daily"):
            daily_accounts[key.split(".")[0]] = frame
    net_evaluation = net_receipt = None
    for filename, key in _JSON.items():
        item = _load_json(_file_bytes(root / filename))
        if _json_hash(item) != hashes[key]:
            raise ValueError(f"zero-fee normalized JSON mismatch: {key}")
        if key == "net.evaluation":
            if (not isinstance(item, dict) or set(item) != _EVALUATION_KEYS or item.get("status") != "UNKNOWN"
                    or item.get("numeric_status") not in {"PASS", "FAIL", "UNKNOWN"}
                    or ((item.get("candidate") is None) != (item.get("benchmark") is None))
                    or any(stats is not None and (not isinstance(stats, dict) or set(stats) != _ACCOUNT_STATS_KEYS
                                                   or not isinstance(stats.get("annual_returns"), dict)
                                                   or set(stats["annual_returns"]) != {str(y) for y in range(2022, 2026)})
                           for stats in (item.get("candidate"), item.get("benchmark")))):
                raise ValueError("net economic gate must remain UNKNOWN with valid evaluation schema")
            net_evaluation = item
        if key == "net.research_receipt":
            net_receipt = item
    if (not isinstance(net_receipt, dict) or set(net_receipt) != _NET_RECEIPT_KEYS
            or net_receipt.get("status") != "UNKNOWN"
            or net_receipt.get("evidence_tier") != "synthetic_or_unadmitted_research_only"
            or net_receipt.get("unverified_evidence") != list(REQUIRED_UNVERIFIED)
            or net_receipt.get("limitations") != _RUN_LIMITATIONS
            or _json_hash(net_receipt) != receipt["net_receipt_sha256"]
            or _json_hash({key: net_receipt[key] for key in _NET_METADATA}) != net_receipt.get("metadata_sha256")
            or net_receipt["metadata_sha256"] != receipt["net_metadata_sha256"]
            or net_receipt.get("input_sha256") != receipt["net_input_sha256"]
            or net_receipt.get("code_sha256") != receipt["net_code_sha256"]
            or net_receipt.get("output_sha256") != receipt["net_output_sha256"]):
        raise ValueError("linked net research receipt mismatch")
    for field, key in (("signal_audit", "asof.signal_audit"), ("membership_audit", "asof.membership_audit"),
                       ("candidate_order_audit", "candidate.strategy_audit"),
                       ("benchmark_order_audit", "benchmark.strategy_audit"),
                       ("candidate_ledger_audit", "candidate.arithmetic_audit"),
                       ("benchmark_ledger_audit", "benchmark.arithmetic_audit")):
        if _json_hash(net_receipt.get(field)) != net_receipt["output_sha256"].get(key):
            raise ValueError(f"linked net audit mismatch: {field}")
        required = _NET_AUDIT_LIMITS[field]
        item = net_receipt.get(field)
        if not isinstance(item, dict) or any(item.get(name) != value for name, value in required.items()):
            raise ValueError(f"linked net unverified evidence altered: {field}")
    comparison = receipt.get("comparison")
    if (not isinstance(comparison, dict)
            or set(comparison) != {"status", "scenario", "annual", "oos_2022_2025", "net_gate_status",
                                   "net_numeric_status", "basis", "limitations"}
            or comparison.get("status") != "DESCRIPTIVE_ONLY_NOT_ADMITTED"
            or comparison.get("scenario") != SCENARIO or comparison.get("net_gate_status") != "UNKNOWN"
            or comparison.get("net_numeric_status") != net_evaluation.get("numeric_status")
            or comparison.get("basis") != "each account uses its own preceding-period NAV; returns are arithmetic differences"
            or comparison.get("limitations") != LIMITATIONS or _json_hash(comparison) != hashes["comparison"]
            or not isinstance(comparison.get("annual"), dict)
            or set(comparison["annual"]) != {str(y) for y in range(2005, 2026)}
            or not all(_valid_period(value) for value in comparison["annual"].values())
            or not _valid_period(comparison.get("oos_2022_2025"))):
        raise ValueError("invalid zero-fee comparison semantics")
    for year, period in comparison["annual"].items():
        for label in _LABELS:
            expected = _zero_return(daily_accounts[f"zero_{label}"], int(year))
            if period[f"zero_fee_{label}"] != expected:
                raise ValueError("zero-fee annual result does not match exported account")
    annual_net_status = "MATCHED_RECORDED_EVALUATION_ONLY_NOT_ADMITTED"
    for label in _LABELS:
        stats = net_evaluation.get(label)
        annual = stats.get("annual_returns") if isinstance(stats, dict) else None
        if not isinstance(annual, dict) or not {str(y) for y in range(2022, 2026)} <= set(annual):
            annual_net_status = "UNAVAILABLE_NOT_VERIFIED"
            continue
        for year in range(2022, 2026):
            if comparison["annual"][str(year)][f"net_{label}"] != annual[str(year)]:
                raise ValueError("net annual result does not match linked evaluation")
    for label in _LABELS:
        if comparison["oos_2022_2025"][f"zero_fee_{label}"] != _zero_return(daily_accounts[f"zero_{label}"]):
            raise ValueError("zero-fee OOS result does not match exported account")
        stats = net_evaluation.get(label)
        expected_net = stats.get("total_return") if isinstance(stats, dict) else None
        if comparison["oos_2022_2025"][f"net_{label}"] != expected_net:
            raise ValueError("net OOS result does not match frozen evaluation")
    for label in _LABELS:
        for suffix in ("ledger", "order"):
            item = receipt.get(f"{label}_{suffix}_audit")
            key = f"zero_{label}.{suffix}_audit"
            if (not isinstance(item, dict) or item.get("cost_scenario") != SCENARIO
                    or item.get("source_completeness") != "unknown" or _json_hash(item) != hashes[key]
                    or (suffix == "ledger" and (item.get("arithmetic") != "pass"
                                                or item.get("execution_realism") != "unknown"))
                    or (suffix == "order" and (item.get("order_conformance_given_scores") not in {"pass", "unknown"}
                                                or item.get("signal_conformance") != "requires_separate_audit"
                                                or item.get("calendar_completeness") != "unknown"
                                                or item.get("ledger_arithmetic") != "requires_separate_audit"
                                                or item.get("fill_realism") != "unknown"))):
                raise ValueError(f"invalid zero-fee audit: {key}")
    provenance = _load_json(_file_bytes(root / "input_provenance.json"))
    if (not isinstance(provenance, dict) or set(provenance) != _PROVENANCE_KEYS
            or provenance.get("status") not in {"UNKNOWN", "RECORDED_BYTES_ONLY_NOT_ADMITTED"}
            or provenance.get("normalized_input_sha256") != receipt.get("net_input_sha256")):
        raise ValueError("zero-fee input provenance mismatch")
    if provenance["status"] == "UNKNOWN":
        if (provenance["bundle_manifest_sha256"] is not None or provenance["kind"] is not None
                or provenance["origin"] is not None or provenance["source_file_fingerprints"] != {}
                or provenance["limitations"] != _UNKNOWN_PROVENANCE):
            raise ValueError("invalid unknown provenance")
    else:
        sources = provenance["source_file_fingerprints"]
        if (not isinstance(provenance["bundle_manifest_sha256"], str)
                or not SHA_RE.fullmatch(provenance["bundle_manifest_sha256"])
                or provenance["kind"] not in {"synthetic", "unadmitted_real"}
                or not _origin_valid(provenance["origin"]) or provenance["limitations"] != _RECORDED_PROVENANCE
                or not isinstance(sources, dict) or not sources):
            raise ValueError("invalid recorded provenance")
        names = sorted(name for name in sources if isinstance(name, str) and SOURCE_RE.fullmatch(name))
        if (set(names) != set(sources) or names != [f"sources/{i:04d}.bin" for i in range(len(names))]
                or any(not isinstance(spec, dict) or set(spec) != {"sha256", "bytes"}
                       or not isinstance(spec["sha256"], str) or not SHA_RE.fullmatch(spec["sha256"])
                       or isinstance(spec["bytes"], bool) or not isinstance(spec["bytes"], int) or spec["bytes"] < 0
                       for spec in sources.values())):
            raise ValueError("invalid source fingerprints")
    if source_bundle is not None:
        from research.high_quality_factors.asof_input_bundle import read_asof_bundle
        from hashlib import sha256
        _, _, actual, original = read_asof_bundle(source_bundle)
        sources = {name: spec for name, spec in actual["files"].items() if name.startswith("sources/")}
        if (provenance.get("status") != "RECORDED_BYTES_ONLY_NOT_ADMITTED"
                or provenance.get("bundle_manifest_sha256") != sha256(original).hexdigest()
                or actual["normalized_input_sha256"] != receipt["net_input_sha256"]
                or provenance.get("source_file_fingerprints") != sources
                or provenance.get("origin") != actual["origin"] or provenance.get("kind") != actual["kind"]):
            raise ValueError("zero-fee source bundle mismatch")
    for filename, spec in manifest["files"].items():
        if _file_spec(root / filename) != spec:
            raise ValueError(f"zero-fee export changed during verification: {filename}")
    if _file_bytes(root / "manifest.json") != manifest_original:
        raise ValueError("zero-fee export manifest changed during verification")
    return {"status": "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED", "files": len(_FILES),
            "source_bundle": "MATCHED_BYTES_ONLY_NOT_ADMITTED" if source_bundle is not None else "NOT_CHECKED",
            "net_annual_2022_2025": annual_net_status,
            "net_annual_2005_2021": "UNAVAILABLE_NOT_VERIFIED",
            "metadata_sha256": manifest["metadata_sha256"], "limitations": _EXPORT_LIMITATIONS}
