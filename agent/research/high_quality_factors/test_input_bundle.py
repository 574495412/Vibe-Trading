"""Round-trip and adversarial checks on synthetic inputs only."""
import json
import os
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from research.high_quality_factors import input_bundle as bundle_module
from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.input_bundle import _execute, read_bundle, write_bundle
from research.high_quality_factors.test_research_runner import generated_inputs


ORIGIN = {"description": "synthetic fixture", "version": "v1", "license_status": "synthetic", "uri": "local:fixture"}


@pytest.fixture
def sample(tmp_path):
    idx = pd.date_range("2024-01-02 16:00", periods=3, freq="B", tz="America/New_York")
    names = ["A", "B"]
    price = pd.DataFrame(100., index=idx, columns=names)
    member = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    times = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in names}, index=idx)
    status = pd.DataFrame("allowed", index=idx, columns=names)
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx, name="session_open_at")
    frames = {"raw_open": price.copy(), "raw_close": price.copy(), "adjusted_close": price.copy(),
              "membership": member, "membership_known_at": times, "session_open_at": opening,
              "trade_status": status, "trade_status_known_at": times.copy()}
    actions = [CorporateAction("A", "split", idx[1], idx[0], 2)]
    source = tmp_path / "input-source"
    source.write_bytes(b"synthetic source, not market observations")
    return frames, actions, source


def _write(path, sample, kind="synthetic"):
    frames, actions, source = sample
    return write_bundle(path, frames, actions, kind=kind, origin=ORIGIN, sources=[source])


def test_byte_and_normalized_hashes_bind_inputs_without_admitting_source(tmp_path, sample):
    bundle = tmp_path / "bundle"
    created = _write(bundle, sample)
    frames, actions, observed, original_manifest = read_bundle(bundle)
    assert observed == created and observed["kind"] == "synthetic"
    assert sha256(original_manifest).hexdigest() == sha256((bundle / "manifest.json").read_bytes()).hexdigest()
    assert len(observed["files"]) == 10 and "sources/0000.bin" in observed["files"]
    for name in sample[0]:
        if isinstance(frames[name], pd.Series):
            pd.testing.assert_series_equal(frames[name], sample[0][name], check_freq=False)
        else:
            pd.testing.assert_frame_equal(frames[name], sample[0][name], check_freq=False)
    assert actions == sample[1]
    with pytest.raises(FileExistsError):
        _write(bundle, sample)


@pytest.mark.parametrize("filename", ["raw_open.parquet", "corporate_actions.json", "sources/0000.bin"])
def test_tampering_with_any_input_or_original_source_is_rejected(tmp_path, sample, filename):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    with (bundle / filename).open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(ValueError, match="mismatch"):
        read_bundle(bundle)


def test_path_traversal_and_extra_files_are_refused(tmp_path, sample):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    path = bundle / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["files"]["../outside"] = {"sha256": "0" * 64, "bytes": 0}
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="unsafe"):
        read_bundle(bundle)
    path.write_text(json.dumps(_write(tmp_path / "other", sample)))
    (bundle / "unexpected").write_text("x")
    with pytest.raises(ValueError, match="unexpected"):
        read_bundle(bundle)


def test_symlink_and_missing_input_are_rejected_without_overwriting(tmp_path, sample):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    (bundle / "sources/0000.bin").unlink()
    (bundle / "sources/0000.bin").symlink_to(sample[2])
    with pytest.raises((ValueError, OSError)):
        read_bundle(bundle)
    (bundle / "sources/0000.bin").unlink()
    with pytest.raises(ValueError, match="unexpected source"):
        read_bundle(bundle)
    with pytest.raises(FileExistsError):
        _write(bundle, sample)


def test_source_copy_changed_during_construction_never_gets_manifest(tmp_path, sample, monkeypatch):
    bundle = tmp_path / "bundle"
    original = bundle_module._read_payload
    def altered(root, manifest):
        result = original(root, manifest)
        (root / "sources/0000.bin").write_bytes(b"altered source copy")
        return result
    monkeypatch.setattr(bundle_module, "_read_payload", altered)
    with pytest.raises(ValueError, match="changed during construction"):
        _write(bundle, sample)
    assert bundle.is_dir() and not (bundle / "manifest.json").exists()


def test_naive_timestamps_and_unaligned_inputs_fail_closed(tmp_path, sample):
    frames, actions, source = sample
    frames["membership_known_at"] = frames["membership_known_at"].apply(lambda x: x.dt.tz_localize(None))
    with pytest.raises(ValueError, match="timezones"):
        write_bundle(tmp_path / "bad", frames, actions, kind="synthetic", origin=ORIGIN, sources=[source])
    frames["membership_known_at"] = frames["trade_status_known_at"]
    frames["raw_close"] = frames["raw_close"].iloc[:-1]
    with pytest.raises(ValueError, match="align"):
        write_bundle(tmp_path / "bad", frames, actions, kind="synthetic", origin=ORIGIN, sources=[source])


def test_numeric_strings_in_actions_are_not_admitted_even_with_consistent_file_hash(tmp_path, sample):
    frames, actions, source = sample
    with pytest.raises(ValueError, match="action numbers"):
        write_bundle(tmp_path / "bad", frames, [replace(actions[0], value="2")],
                     kind="synthetic", origin=ORIGIN, sources=[source])
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    path = bundle / "corporate_actions.json"
    rows = json.loads(path.read_text())
    rows[0]["value"] = "2"
    payload = json.dumps(rows).encode()
    path.write_bytes(payload)
    manifest_path = bundle / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["corporate_actions.json"] = {"sha256": sha256(payload).hexdigest(), "bytes": len(payload)}
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="action numbers"):
        read_bundle(bundle)


def test_unadmitted_real_cannot_run_and_failed_receipt_is_retained(tmp_path, sample):
    bundle = tmp_path / "real"
    _write(bundle, sample, kind="unadmitted_real")
    with pytest.raises(ValueError, match="unadmitted real"):
        _execute(bundle)
    output = tmp_path / "failed.json"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    cmd = [sys.executable, "-m", "research.high_quality_factors.input_bundle", "run", str(bundle), "--output", str(output)]
    process = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert process.returncode != 0
    receipt = json.loads(output.read_text())
    assert receipt["status"] == "UNKNOWN" and receipt["outcome"] == "failed"
    assert "unadmitted real" in receipt["reason"]
    before = output.read_bytes()
    assert subprocess.run(cmd, env=env, capture_output=True).returncode != 0
    assert output.read_bytes() == before


@pytest.mark.parametrize("command", ["inspect", "run"])
def test_manifest_replaced_immediately_after_load_never_binds_new_bytes_to_old_inputs(tmp_path, sample, monkeypatch, command):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    original_read = bundle_module.read_bundle
    def racing_read(path):
        result = original_read(path)
        path = Path(path) / "manifest.json"
        path.write_bytes(path.read_bytes() + b" ")
        return result
    monkeypatch.setattr(bundle_module, "read_bundle", racing_read)
    monkeypatch.setattr(bundle_module, "safe_run_research_fixture", lambda **kwargs: {"outcome": "completed_unadmitted"})
    output = tmp_path / "failure.json"
    assert bundle_module.main([command, str(bundle), "--output", str(output)]) == 1
    receipt = json.loads(output.read_text())
    assert receipt["status"] == "UNKNOWN" and receipt["outcome"] == "failed"
    assert "manifest changed" in receipt["reason"]
    assert "bundle_manifest_sha256" not in receipt


def test_input_source_mutated_during_run_produces_failure(tmp_path, sample, monkeypatch):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    def change_source(**kwargs):
        (bundle / "sources/0000.bin").write_bytes(b"changed")
        return {"outcome": "completed_unadmitted"}
    monkeypatch.setattr(bundle_module, "safe_run_research_fixture", change_source)
    with pytest.raises(ValueError, match="changed during run"):
        _execute(bundle)


def test_bundle_protocol_change_during_run_fails_closed(tmp_path, sample, monkeypatch):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    original_spec = bundle_module._file_spec
    protocol_checks = 0
    def changing_spec(path):
        nonlocal protocol_checks
        result = original_spec(path)
        if Path(path).name == "INPUT_BUNDLE.md":
            protocol_checks += 1
            if protocol_checks > 1:
                return {**result, "sha256": "0" * 64}
        return result
    monkeypatch.setattr(bundle_module, "_file_spec", changing_spec)
    monkeypatch.setattr(bundle_module, "safe_run_research_fixture", lambda **kwargs: {"outcome": "completed_unadmitted"})
    output = tmp_path / "failure.json"
    assert bundle_module.main(["run", str(bundle), "--output", str(output)]) == 1
    receipt = json.loads(output.read_text())
    assert receipt["status"] == "UNKNOWN" and "protocol changed" in receipt["reason"]


@pytest.mark.parametrize("location", ["root", "sources", "alias"])
def test_receipt_cannot_be_created_inside_bundle_even_via_alias(tmp_path, sample, location):
    bundle = tmp_path / "bundle"
    _write(bundle, sample)
    if location == "root":
        output = bundle / "report.json"
    elif location == "sources":
        output = bundle / "sources" / "report.json"
    else:
        alias = tmp_path / "alias"
        alias.symlink_to(bundle, target_is_directory=True)
        output = alias / "report.json"
    with pytest.raises(ValueError, match="outside the bundle"):
        bundle_module.main(["inspect", str(bundle), "--output", str(output)])
    assert not output.exists()
    read_bundle(bundle)


def test_full_synthetic_bundle_repeats_in_two_fresh_processes(tmp_path, generated_inputs):
    raw_open, raw_close, adjusted, member, known, opening, actions, *_ = generated_inputs
    trade_status, trade_known = generated_inputs[-2:]
    frames = {"raw_open": raw_open, "raw_close": raw_close, "adjusted_close": adjusted,
              "membership": member, "membership_known_at": known,
              "session_open_at": opening.rename("session_open_at"), "trade_status": trade_status,
              "trade_status_known_at": trade_known}
    source = tmp_path / "generated-input-source"
    source.write_text("all panels are deterministic synthetic fixtures")
    bundle = tmp_path / "bundle"
    write_bundle(bundle, frames, actions, kind="synthetic", origin=ORIGIN, sources=[source])
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    receipts = []
    for name in ("first.json", "second.json"):
        output = tmp_path / name
        cmd = [sys.executable, "-m", "research.high_quality_factors.input_bundle", "run", str(bundle), "--output", str(output)]
        process = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180)
        assert process.returncode == 0, (process.stderr, output.read_text() if output.exists() else "")
        receipts.append(json.loads(output.read_text()))
    assert receipts[0] == receipts[1]
    assert receipts[0]["status"] == "UNKNOWN"
    assert receipts[0]["result"]["outcome"] == "completed_unadmitted"
    assert receipts[0]["kind_is_unauthenticated_caller_declaration"] is True
    assert receipts[0]["bundle_protocol_sha256"] == sha256(Path(bundle_module.__file__).with_name("INPUT_BUNDLE.md").read_bytes()).hexdigest()
