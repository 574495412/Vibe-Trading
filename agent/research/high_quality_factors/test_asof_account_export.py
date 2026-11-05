"""Full synthetic-run exports; no real source or execution is admitted."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.asof_account_export import (
    _FILES, _METADATA, _OUTPUT_KEYS, export_asof_run, verify_asof_export,
)
from research.high_quality_factors.asof_input_bundle import read_asof_bundle, write_asof_bundle
from research.high_quality_factors.asof_research_runner import run_asof_fixture
from research.high_quality_factors.research_runner import _json_hash
from research.high_quality_factors.test_research_runner import generated_inputs


@pytest.fixture(scope="module")
def recorded(generated_inputs, tmp_path_factory):
    root = tmp_path_factory.mktemp("asof-export")
    raw_open, raw_close, adjusted, membership, known, opening, actions, *_ = generated_inputs
    status, status_known = generated_inputs[-2:]
    versions = adjusted.rename_axis(index="price_date", columns="id").stack().rename("adjusted_close").reset_index()
    versions["known_at"] = versions["price_date"]
    versions["revision_id"] = "original"
    versions["state"] = "value"
    first = raw_close.index[raw_close.index.tz_convert("America/New_York").date == pd.Timestamp("2020-03-31").date()][0]
    known_revision = pd.Timestamp("2020-04-15 16:00", tz="America/New_York").tz_convert("UTC")
    versions = pd.concat([versions, pd.DataFrame([
        {"id": "A", "price_date": first, "known_at": known_revision,
         "revision_id": "r1", "state": "value", "adjusted_close": 10.},
        {"id": "A", "price_date": first, "known_at": known_revision,
         "revision_id": "r2", "state": "withdrawn", "adjusted_close": np.nan},
    ])], ignore_index=True)
    frames = {"raw_open": raw_open, "raw_close": raw_close, "versions": versions,
              "membership": membership, "membership_known_at": known,
              "session_open_at": opening.rename("session_open_at"),
              "trade_status": status, "trade_status_known_at": status_known}
    source = root / "invented.bin"
    source.write_bytes(b"invented fixture, not vendor data")
    bundle = root / "bundle"
    write_asof_bundle(bundle, frames, actions, kind="synthetic",
                      origin={"description": "invented", "version": "1", "license_status": "synthetic", "uri": "local:test"},
                      sources=[source])
    loaded, loaded_actions, _, _ = read_asof_bundle(bundle)
    run = run_asof_fixture(**loaded, corporate_actions=loaded_actions)
    output = root / "export"
    manifest = export_asof_run(run, output, source_bundle=bundle)
    return root, bundle, run, output, manifest


def _digest(path):
    data = path.read_bytes()
    return {"sha256": sha256(data).hexdigest(), "bytes": len(data)}


def _clone(recorded, tmp_path):
    destination = tmp_path / "copy"
    shutil.copytree(recorded[3], destination)
    return destination


def _rewrite_file_and_manifest(root, filename, payload):
    (root / filename).write_bytes(payload)
    path = root / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["files"][filename] = _digest(root / filename)
    path.write_text(json.dumps(manifest, sort_keys=True))
    return manifest


def _rewrite_receipt_and_manifest(root, receipt, extra_files=()):
    receipt["metadata_sha256"] = _json_hash({name: receipt[name] for name in _METADATA})
    path = root / "research_receipt.json"
    path.write_text(json.dumps(receipt))
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for name in ("research_receipt.json", *extra_files):
        manifest["files"][name] = _digest(root / name)
    manifest["metadata_sha256"] = receipt["metadata_sha256"]
    manifest["research_receipt_sha256"] = _json_hash(receipt)
    manifest_path.write_text(json.dumps(manifest))


def test_exports_complete_account_trace_and_numeric_evaluation_without_admission(recorded):
    _, bundle, run, output, manifest = recorded
    verified = verify_asof_export(output, source_bundle=bundle)
    assert verified["status"] == "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED"
    assert verified["source_bundle"] == "MATCHED_BYTES_ONLY_NOT_ADMITTED"
    assert manifest["status"] == "COMPLETE_DESCRIPTIVE_ASOF_EXPORT_NOT_ADMITTED"
    assert set(manifest["files"]) == _FILES
    assert set(run.output_sha256) == _OUTPUT_KEYS
    assert len(pd.read_parquet(output / "candidate_daily.parquet")) == len(run.candidate.daily)
    assert len(pd.read_parquet(output / "benchmark_orders.parquet")) == len(run.benchmark.orders)
    trace = pd.read_parquet(output / "asof_observations.parquet")
    assert len(trace) == len(run.asof.observations)
    assert "latest_timestamp_conflict" in set(trace.reason)
    assert json.loads((output / "evaluation.json").read_text())["status"] == "UNKNOWN"
    assert json.loads((output / "evaluation.json").read_text())["numeric_status"] == run.evaluation.numeric_status
    assert json.loads((output / "membership_audit.json").read_text()) == run.membership_audit
    provenance = json.loads((output / "input_provenance.json").read_text())
    assert provenance["normalized_input_sha256"] == run.input_sha256
    assert provenance["source_file_fingerprints"]["sources/0000.bin"]["sha256"]
    assert not (output / "sources").exists()
    assert "zero-fee counterfactual" in " ".join(manifest["limitations"])
    with pytest.raises(FileExistsError):
        export_asof_run(run, output, source_bundle=bundle)
    with pytest.raises(ValueError, match="outside"):
        export_asof_run(run, bundle / "nested", source_bundle=bundle)


def test_file_tampering_and_extra_files_are_rejected(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    with (output / "candidate_orders.parquet").open("ab") as stream:
        stream.write(b"corruption")
    with pytest.raises(ValueError, match="file mismatch"):
        verify_asof_export(output)
    output = tmp_path / "second"
    shutil.copytree(recorded[3], output)
    (output / "extra").write_text("x")
    with pytest.raises(ValueError, match="file set"):
        verify_asof_export(output)


def test_normalized_content_check_defeats_rewritten_file_byte_hash(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    file = output / "candidate_daily.parquet"
    frame = pd.read_parquet(file)
    frame.iloc[0, frame.columns.get_loc("nav")] += 1.
    frame.to_parquet(file, engine="pyarrow")
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"][file.name] = _digest(file)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="normalized frame mismatch"):
        verify_asof_export(output)


def test_new_output_hash_cannot_be_silently_omitted(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    receipt_path = output / "research_receipt.json"
    receipt = json.loads(receipt_path.read_text())
    receipt["output_sha256"]["new.unexported.audit"] = "f" * 64
    receipt["metadata_sha256"] = _json_hash({name: receipt[name] for name in _METADATA})
    receipt_path.write_text(json.dumps(receipt))
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"][receipt_path.name] = _digest(receipt_path)
    manifest["metadata_sha256"] = receipt["metadata_sha256"]
    manifest["research_receipt_sha256"] = _json_hash(receipt)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="cover every output hash"):
        verify_asof_export(output)


def test_metadata_and_source_bundle_corruption_are_not_authenticated(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    path = output / "membership_audit.json"
    value = json.loads(path.read_text())
    value["source_completeness"] = "pass"
    _rewrite_file_and_manifest(output, path.name, json.dumps(value).encode())
    with pytest.raises(ValueError, match="normalized JSON mismatch"):
        verify_asof_export(output)
    source_copy = tmp_path / "source-copy"
    shutil.copytree(recorded[1], source_copy)
    (source_copy / "sources/0000.bin").write_bytes(b"changed")
    with pytest.raises(ValueError, match="mismatch"):
        verify_asof_export(recorded[3], source_bundle=source_copy)


def test_provenance_promotion_is_rejected_even_when_file_hash_is_rewritten(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    file = output / "input_provenance.json"
    provenance = json.loads(file.read_text())
    provenance["status"] = "SOURCE_AUTHENTICATED_AND_ADMITTED"
    _rewrite_file_and_manifest(output, file.name, json.dumps(provenance).encode())
    with pytest.raises(ValueError, match="invalid provenance status"):
        verify_asof_export(output)


def test_economic_pass_is_rejected_even_after_all_dependent_hashes_are_rewritten(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    evaluation_path = output / "evaluation.json"
    evaluation = json.loads(evaluation_path.read_text())
    evaluation["status"] = "PASS"
    evaluation_path.write_text(json.dumps(evaluation))
    receipt = json.loads((output / "research_receipt.json").read_text())
    receipt["output_sha256"]["evaluation"] = _json_hash(evaluation)
    _rewrite_receipt_and_manifest(output, receipt, ["evaluation.json"])
    with pytest.raises(ValueError, match="evaluation must remain UNKNOWN"):
        verify_asof_export(output)


def test_removed_unverified_evidence_is_rejected_after_hash_rewrite(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    receipt = json.loads((output / "research_receipt.json").read_text())
    receipt["unverified_evidence"] = []
    _rewrite_receipt_and_manifest(output, receipt)
    with pytest.raises(ValueError, match="research receipt mismatch"):
        verify_asof_export(output)


def test_added_receipt_promotion_field_is_rejected_after_hash_rewrite(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    receipt = json.loads((output / "research_receipt.json").read_text())
    receipt["production_eligible"] = True
    _rewrite_receipt_and_manifest(output, receipt)
    with pytest.raises(ValueError, match="research receipt mismatch"):
        verify_asof_export(output)


def test_added_evaluation_promotion_field_is_rejected_after_hash_rewrite(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    path = output / "evaluation.json"
    value = json.loads(path.read_text())
    value["data_admitted"] = True
    path.write_text(json.dumps(value))
    receipt = json.loads((output / "research_receipt.json").read_text())
    receipt["output_sha256"]["evaluation"] = _json_hash(value)
    _rewrite_receipt_and_manifest(output, receipt, ["evaluation.json"])
    with pytest.raises(ValueError, match="evaluation must remain UNKNOWN"):
        verify_asof_export(output)


def test_manifest_cannot_hide_fixed_limitations(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    path = output / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["limitations"] = []
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="manifest or file set"):
        verify_asof_export(output)


def test_source_completeness_promotion_is_rejected_after_hash_rewrite(recorded, tmp_path):
    output = _clone(recorded, tmp_path)
    audit_path = output / "membership_audit.json"
    audit = json.loads(audit_path.read_text())
    audit["source_completeness"] = "pass"
    audit_path.write_text(json.dumps(audit))
    receipt = json.loads((output / "research_receipt.json").read_text())
    receipt["membership_audit"] = audit
    receipt["output_sha256"]["asof.membership_audit"] = _json_hash(audit)
    _rewrite_receipt_and_manifest(output, receipt, ["membership_audit.json"])
    with pytest.raises(ValueError, match="unverified evidence altered"):
        verify_asof_export(output)


def test_all_missing_versions_export_unknown_signal_and_numeric_failure(generated_inputs, tmp_path):
    raw_open, raw_close, _, membership, known, opening, actions, *_ = generated_inputs
    status, status_known = generated_inputs[-2:]
    versions = pd.DataFrame({"id": pd.Series(dtype=object), "price_date": pd.Series(dtype="datetime64[ns, UTC]"),
                             "known_at": pd.Series(dtype="datetime64[ns, UTC]"), "revision_id": pd.Series(dtype=object),
                             "state": pd.Series(dtype=object), "adjusted_close": pd.Series(dtype=float)})
    run = run_asof_fixture(raw_open, raw_close, versions, membership, known, opening,
                           corporate_actions=actions, trade_status=status, trade_status_known_at=status_known)
    assert run.candidate.orders.empty and run.signal_audit["signal_conformance"] == "unknown"
    assert run.evaluation.status == "UNKNOWN" and run.evaluation.numeric_status == "FAIL"
    output = tmp_path / "all-missing"
    export_asof_run(run, output)
    assert verify_asof_export(output)["status"] == "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED"
    evaluation = json.loads((output / "evaluation.json").read_text())
    assert evaluation["status"] == "UNKNOWN" and evaluation["numeric_status"] == "FAIL"
    assert json.loads((output / "signal_audit.json").read_text())["signal_conformance"] == "unknown"
    assert json.loads((output / "input_provenance.json").read_text())["status"] == "UNKNOWN"
