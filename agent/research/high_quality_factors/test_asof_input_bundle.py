"""As-of v2 persistence checks use invented data only."""
import json
import os
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors import asof_input_bundle as module
from research.high_quality_factors.asof_input_bundle import read_asof_bundle, write_asof_bundle
from research.high_quality_factors.input_bundle import read_bundle
from research.high_quality_factors.test_research_runner import generated_inputs


ORIGIN = {"description": "invented versions", "version": "1", "license_status": "synthetic", "uri": "local:fixture"}


@pytest.fixture
def small(tmp_path):
    idx = pd.date_range("2020-03-31 16:00", periods=3, freq="B", tz="America/New_York")
    names = ["A", "B"]
    raw = pd.DataFrame(100., index=idx, columns=names)
    member = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    times = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in names}, index=idx)
    open_times = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx, name="session_open_at")
    versions = pd.DataFrame([
        {"id": "A", "price_date": idx[0], "known_at": idx[0], "revision_id": "v0", "state": "value", "adjusted_close": 10.},
        {"id": "A", "price_date": idx[0], "known_at": idx[1], "revision_id": "v1", "state": "missing", "adjusted_close": np.nan},
        {"id": "A", "price_date": idx[0], "known_at": idx[1], "revision_id": "v2", "state": "withdrawn", "adjusted_close": np.nan},
        {"id": "A", "price_date": idx[0], "known_at": idx[2], "revision_id": "v3", "state": "value", "adjusted_close": 12.},
    ])
    frames = {"raw_open": raw.copy(), "raw_close": raw.copy(), "versions": versions,
              "membership": member, "membership_known_at": times, "session_open_at": open_times,
              "trade_status": pd.DataFrame("allowed", index=idx, columns=names),
              "trade_status_known_at": times.copy()}
    source = tmp_path / "invented.bin"
    source.write_bytes(b"synthetic source, not a vendor file")
    return frames, source


def _write(bundle, small, *, kind="synthetic"):
    frames, source = small
    return write_asof_bundle(bundle, frames, [], kind=kind, origin=ORIGIN, sources=[source])


def test_complete_ordered_revision_table_roundtrips_without_static_panel(tmp_path, small):
    bundle = tmp_path / "bundle"
    result = _write(bundle, small)
    frames, actions, observed, manifest_bytes = read_asof_bundle(bundle)
    assert observed == result and manifest_bytes == (bundle / "manifest.json").read_bytes()
    assert "versions.parquet" in observed["files"] and "adjusted_close.parquet" not in observed["files"]
    assert frames["versions"].revision_id.tolist() == ["v0", "v1", "v2", "v3"]
    assert frames["versions"].state.tolist() == ["value", "missing", "withdrawn", "value"]
    assert frames["versions"].iloc[1].known_at == frames["versions"].iloc[2].known_at
    pd.testing.assert_frame_equal(frames["versions"], small[0]["versions"], check_freq=False)
    assert actions == []
    with pytest.raises(ValueError, match="manifest"):
        read_bundle(bundle)  # v1 cannot silently treat versions as a static panel
    with pytest.raises(FileExistsError):
        _write(bundle, small)


@pytest.mark.parametrize("file", ["versions.parquet", "corporate_actions.json", "sources/0000.bin"])
def test_modification_of_version_action_or_original_source_bytes_is_rejected(tmp_path, small, file):
    bundle = tmp_path / "bundle"
    _write(bundle, small)
    with (bundle / file).open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="mismatch"):
        read_asof_bundle(bundle)


def test_path_traversal_extra_file_and_symlink_are_not_accepted(tmp_path, small):
    bundle = tmp_path / "bundle"
    _write(bundle, small)
    path = bundle / "manifest.json"
    original = path.read_bytes()
    manifest = json.loads(original)
    manifest["files"]["../outside"] = {"sha256": "0" * 64, "bytes": 0}
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="unsafe"):
        read_asof_bundle(bundle)
    path.write_bytes(original)
    (bundle / "extra").write_text("x")
    with pytest.raises(ValueError, match="unexpected"):
        read_asof_bundle(bundle)
    (bundle / "extra").unlink()
    (bundle / "sources/0000.bin").unlink()
    (bundle / "sources/0000.bin").symlink_to(small[1])
    with pytest.raises((OSError, ValueError)):
        read_asof_bundle(bundle)


def test_missing_naive_or_retrodated_version_timestamp_is_not_filled(tmp_path, small):
    frames, source = small
    original = frames["versions"]
    frames["versions"] = original.copy()
    frames["versions"]["known_at"] = frames["versions"]["known_at"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="timezone"):
        write_asof_bundle(tmp_path / "bad", frames, [], kind="synthetic", origin=ORIGIN, sources=[source])
    frames["versions"] = original.copy()
    frames["versions"].loc[0, "known_at"] = pd.NaT
    with pytest.raises(ValueError, match="nonmissing"):
        write_asof_bundle(tmp_path / "bad", frames, [], kind="synthetic", origin=ORIGIN, sources=[source])
    frames["versions"] = original.copy()
    frames["versions"].loc[0, "known_at"] -= pd.Timedelta(nanoseconds=1)
    with pytest.raises(ValueError, match="timestamp"):
        write_asof_bundle(tmp_path / "bad", frames, [], kind="synthetic", origin=ORIGIN, sources=[source])


def test_source_copy_changed_during_construction_never_gets_manifest(tmp_path, small, monkeypatch):
    bundle = tmp_path / "bundle"
    original = module._payload
    def altered(root, manifest):
        result = original(root, manifest)
        (root / "sources/0000.bin").write_bytes(b"altered source copy")
        return result
    monkeypatch.setattr(module, "_payload", altered)
    with pytest.raises(ValueError, match="changed during construction"):
        _write(bundle, small)
    assert bundle.is_dir() and not (bundle / "manifest.json").exists()


def test_unadmitted_real_bundle_is_inspectable_but_cannot_run(tmp_path, small, monkeypatch):
    bundle = tmp_path / "bundle"
    _write(bundle, small, kind="unadmitted_real")
    assert read_asof_bundle(bundle)[2]["kind"] == "unadmitted_real"
    monkeypatch.setattr(module, "run_asof_fixture", lambda **kwargs: pytest.fail("real input reached runner"))
    inspect = tmp_path / "inspect.json"
    assert module.main(["inspect", str(bundle), "--output", str(inspect)]) == 0
    assert json.loads(inspect.read_text())["status"] == "UNKNOWN"
    failed = tmp_path / "failure.json"
    assert module.main(["run", str(bundle), "--output", str(failed)]) == 1
    assert json.loads(failed.read_text())["outcome"] == "failed"
    assert "unadmitted real" in json.loads(failed.read_text())["reason"]
    first = failed.read_bytes()
    with pytest.raises(FileExistsError):
        module.main(["run", str(bundle), "--output", str(failed)])
    assert failed.read_bytes() == first


@pytest.mark.parametrize("command", ["inspect", "run"])
def test_manifest_replacement_after_load_does_not_bind_new_manifest(tmp_path, small, monkeypatch, command):
    bundle = tmp_path / "bundle"
    _write(bundle, small)
    original_read = module.read_asof_bundle
    def racing_read(path):
        result = original_read(path)
        path = Path(path) / "manifest.json"
        path.write_bytes(path.read_bytes() + b" ")
        return result
    monkeypatch.setattr(module, "read_asof_bundle", racing_read)
    monkeypatch.setattr(module, "run_asof_fixture", lambda **kwargs: type("Fake", (), {"input_sha256": original_read(bundle)[2]["normalized_input_sha256"]})())
    monkeypatch.setattr(module, "summarize_asof_run", lambda run: {"status": "UNKNOWN"})
    output = tmp_path / "failure.json"
    assert module.main([command, str(bundle), "--output", str(output)]) == 1
    receipt = json.loads(output.read_text())
    assert receipt["outcome"] == "failed" and "manifest changed" in receipt["reason"]
    assert "bundle_manifest_sha256" not in receipt


def test_bundle_protocol_change_during_run_fails_closed(tmp_path, small, monkeypatch):
    bundle = tmp_path / "bundle"
    manifest = _write(bundle, small)
    original_spec = module._file_spec
    protocol_checks = 0
    def changing_spec(path):
        nonlocal protocol_checks
        result = original_spec(path)
        if Path(path).name == "ASOF_INPUT_BUNDLE.md":
            protocol_checks += 1
            if protocol_checks > 1:
                return {**result, "sha256": "0" * 64}
        return result
    monkeypatch.setattr(module, "_file_spec", changing_spec)
    monkeypatch.setattr(module, "run_asof_fixture", lambda **kwargs: SimpleNamespace(input_sha256=manifest["normalized_input_sha256"]))
    monkeypatch.setattr(module, "summarize_asof_run", lambda run: {"status": "UNKNOWN"})
    output = tmp_path / "failure.json"
    assert module.main(["run", str(bundle), "--output", str(output)]) == 1
    receipt = json.loads(output.read_text())
    assert receipt["status"] == "UNKNOWN" and "protocol changed" in receipt["reason"]


@pytest.mark.parametrize("location", ["root", "sources", "alias"])
def test_output_tree_is_never_mutated(tmp_path, small, location):
    bundle = tmp_path / "bundle"
    _write(bundle, small)
    if location == "alias":
        alias = tmp_path / "alias"
        alias.symlink_to(bundle, target_is_directory=True)
        output = alias / "result.json"
    else:
        output = (bundle if location == "root" else bundle / "sources") / "result.json"
    with pytest.raises(ValueError, match="outside"):
        module.main(["inspect", str(bundle), "--output", str(output)])
    assert not output.exists()
    read_asof_bundle(bundle)


def test_asof_full_calendar_runs_twice_in_fresh_processes(generated_inputs, tmp_path):
    raw_open, raw_close, adjusted, membership, known, opening, actions, *_ = generated_inputs
    trade_status, trade_known = generated_inputs[-2:]
    versions = adjusted.rename_axis(index="price_date", columns="id").stack().rename("adjusted_close").reset_index()
    versions["known_at"] = versions["price_date"]
    versions["revision_id"] = "v0"
    versions["state"] = "value"
    first = raw_close.index[raw_close.index.tz_convert("America/New_York").date == pd.Timestamp("2020-03-31").date()][0]
    correction_time = pd.Timestamp("2020-04-15 16:00", tz="America/New_York").tz_convert("UTC")
    corrections = pd.DataFrame([
        {"id": "A", "price_date": first, "known_at": correction_time, "revision_id": "v1", "state": "value", "adjusted_close": 1.},
        {"id": "A", "price_date": first, "known_at": correction_time, "revision_id": "v2", "state": "withdrawn", "adjusted_close": np.nan},
        {"id": "A", "price_date": first, "known_at": correction_time + pd.Timedelta(days=1), "revision_id": "v3", "state": "value", "adjusted_close": 2.},
    ])
    versions = pd.concat([versions, corrections], ignore_index=True)
    frames = {"raw_open": raw_open, "raw_close": raw_close, "versions": versions,
              "membership": membership, "membership_known_at": known,
              "session_open_at": opening.rename("session_open_at"), "trade_status": trade_status,
              "trade_status_known_at": trade_known}
    source = tmp_path / "invented-source.bin"
    source.write_bytes(b"invented full-calendar fixture")
    bundle = tmp_path / "bundle"
    manifest = write_asof_bundle(bundle, frames, actions, kind="synthetic", origin=ORIGIN, sources=[source])
    assert len(read_asof_bundle(bundle)[0]["versions"]) == len(versions)
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    receipts = []
    for filename in ("one.json", "two.json"):
        output = tmp_path / filename
        cmd = [sys.executable, "-m", "research.high_quality_factors.asof_input_bundle", "run", str(bundle), "--output", str(output)]
        process = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180)
        assert process.returncode == 0, (process.stderr, output.read_text() if output.exists() else "")
        receipts.append(json.loads(output.read_text()))
    assert receipts[0] == receipts[1]
    receipt = receipts[0]
    assert receipt["status"] == "UNKNOWN" and receipt["outcome"] == "completed_unadmitted"
    assert receipt["kind_is_unauthenticated_caller_declaration"] is True
    assert receipt["bundle_protocol_sha256"] == sha256(Path(module.__file__).with_name("ASOF_INPUT_BUNDLE.md").read_bytes()).hexdigest()
    assert receipt["research_receipt"]["input_sha256"] == manifest["normalized_input_sha256"]
    assert {"asof.scores", "asof.reasons", "asof.observations", "asof.signal_audit"} <= set(receipt["research_receipt"]["output_sha256"])
