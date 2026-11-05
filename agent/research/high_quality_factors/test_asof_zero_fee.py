"""Full-calendar zero-model-cost comparisons use synthetic inputs only."""

import json
import shutil

import pandas as pd
import pytest

from research.high_quality_factors import asof_zero_fee_export as export_module
from research.high_quality_factors.asof_input_bundle import read_asof_bundle, write_asof_bundle
from research.high_quality_factors.asof_research_runner import run_asof_fixture
from research.high_quality_factors.asof_zero_fee_comparison import (
    _period, run_zero_fee_comparison, summarize_zero_fee_comparison,
)
from research.high_quality_factors.asof_zero_fee_export import export_zero_fee_comparison, verify_zero_fee_export
from research.high_quality_factors.input_bundle import _file_spec, _json_bytes
from research.high_quality_factors.research_runner import _frame_hash, _json_hash
from research.high_quality_factors.test_asof_research_runner import generated_inputs, integrated


@pytest.fixture(scope="module")
def comparison(integrated):
    return run_zero_fee_comparison(integrated[0])


@pytest.fixture(scope="module")
def exported(comparison, tmp_path_factory):
    path = tmp_path_factory.mktemp("zero-fee") / "output"
    export_zero_fee_comparison(comparison, path)
    return path


def test_two_independent_accounts_and_frozen_net_gate(comparison):
    receipt = summarize_zero_fee_comparison(comparison)
    assert receipt["status"] == "NOT_ADMITTED" and receipt["scenario"] == "zero_fee_counterfactual"
    assert comparison.net_run.evaluation.status == "UNKNOWN"
    assert comparison.comparison["net_gate_status"] == "UNKNOWN"
    for label in ("candidate", "benchmark"):
        zero = getattr(comparison, label)
        net = getattr(comparison.net_run, label)
        assert zero.cost_scenario == "zero_fee_counterfactual"
        assert zero.selections == net.selections
        assert zero.daily.fees.eq(0).all() and zero.orders.fee.eq(0).all()
        assert net.daily.fees.sum() > 0
        assert not zero.positions.equals(net.positions)
        assert getattr(comparison, f"{label}_ledger")["cost_scenario"] == zero.cost_scenario
        assert getattr(comparison, f"{label}_orders")["cost_scenario"] == zero.cost_scenario
    assert set(comparison.comparison["annual"]) == {str(y) for y in range(2005, 2026)}
    for label in ("candidate", "benchmark"):
        account = getattr(comparison, label)
        idx = account.daily.index
        years = idx.tz_convert("America/New_York").year
        where = [i for i, y in enumerate(years) if 2022 <= y <= 2025]
        expected = float(account.daily.nav.iloc[where[-1]] / account.daily.nav.iloc[where[0] - 1] - 1.)
        assert comparison.comparison["oos_2022_2025"][f"zero_fee_{label}"] == expected
    assert {"zero_candidate.daily", "zero_benchmark.orders", "comparison", "net.evaluation"} <= set(receipt["output_sha256"])


def test_undefined_year_remains_unknown_and_is_not_zero():
    item = _period(0.2, None, 0.3, 0.1)
    assert item["status"] == "UNKNOWN" and item["net_excess"] is None
    assert item["zero_fee_excess"] == pytest.approx(0.2)


def test_mutated_counterfactual_or_comparison_invalidates_receipt(comparison):
    original = comparison.candidate.daily.iloc[0, 0]
    try:
        comparison.candidate.daily.iloc[0, 0] += 1.
        with pytest.raises(ValueError, match="output changed"):
            summarize_zero_fee_comparison(comparison)
    finally:
        comparison.candidate.daily.iloc[0, 0] = original
    original = comparison.comparison["net_gate_status"]
    try:
        comparison.comparison["net_gate_status"] = "PASS"
        with pytest.raises(ValueError, match="output changed"):
            summarize_zero_fee_comparison(comparison)
    finally:
        comparison.comparison["net_gate_status"] = original


def test_export_contains_both_full_zero_fee_ledgers_and_is_not_admitted(exported):
    receipt = verify_zero_fee_export(exported)
    assert receipt["status"] == "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED"
    assert receipt["source_bundle"] == "NOT_CHECKED"
    assert receipt["net_annual_2022_2025"] == "MATCHED_RECORDED_EVALUATION_ONLY_NOT_ADMITTED"
    assert receipt["net_annual_2005_2021"] == "UNAVAILABLE_NOT_VERIFIED"
    for label in ("candidate", "benchmark"):
        for field in ("daily", "positions", "orders", "events", "stock_receivables"):
            assert (exported / f"zero_{label}_{field}.parquet").is_file()
        for field in ("selections", "ledger_audit", "order_audit", "path_diagnostics"):
            assert (exported / f"zero_{label}_{field}.json").is_file()
    assert json.loads((exported / "net_evaluation.json").read_text())["status"] == "UNKNOWN"
    assert json.loads((exported / "net_research_receipt.json").read_text())["status"] == "UNKNOWN"


def rewrite(copy, filename, key=None, *, update_summary=False):
    """Recompute all unkeyed integrity links after an intentional forgery."""
    receipt_path = copy / "comparison_receipt.json"
    manifest_path = copy / "manifest.json"
    receipt, manifest = json.loads(receipt_path.read_text()), json.loads(manifest_path.read_text())
    if key is not None:
        if filename.endswith(".parquet"):
            receipt["output_sha256"][key] = _frame_hash(pd.read_parquet(copy / filename))
        else:
            value = json.loads((copy / filename).read_text())
            receipt["output_sha256"][key] = _json_hash(value)
            if update_summary:
                receipt["comparison"] = value
        if key == "net.evaluation":
            receipt["net_output_sha256"]["evaluation"] = receipt["output_sha256"][key]
            net_path = copy / "net_research_receipt.json"
            net = json.loads(net_path.read_text())
            net["output_sha256"]["evaluation"] = receipt["output_sha256"][key]
            net["metadata_sha256"] = _json_hash({name: net[name] for name in export_module._NET_METADATA})
            net_path.write_bytes(_json_bytes(net))
            receipt["net_metadata_sha256"] = net["metadata_sha256"]
            receipt["net_receipt_sha256"] = _json_hash(net)
            receipt["output_sha256"]["net.research_receipt"] = _json_hash(net)
            manifest["files"]["net_research_receipt.json"] = _file_spec(net_path)
        receipt["metadata_sha256"] = _json_hash({name: receipt[name] for name in export_module._METADATA})
        receipt_path.write_bytes(_json_bytes(receipt))
        manifest["metadata_sha256"] = receipt["metadata_sha256"]
        manifest["receipt_sha256"] = _json_hash(receipt)
        manifest["files"]["comparison_receipt.json"] = _file_spec(receipt_path)
    manifest["files"][filename] = _file_spec(copy / filename)
    manifest_path.write_bytes(_json_bytes(manifest))


def test_rehashed_nonzero_fee_is_still_rejected(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    name = "zero_candidate_orders.parquet"
    orders = pd.read_parquet(target / name)
    orders.loc[orders.index[0], "fee"] = 1.
    orders.to_parquet(target / name)
    rewrite(target, name, "zero_candidate.orders")
    with pytest.raises(ValueError, match="zero modeled fees"):
        verify_zero_fee_export(target)


def test_rehashed_net_gate_promotion_is_still_rejected(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    name = "net_evaluation.json"
    value = json.loads((target / name).read_text())
    value["status"] = "PASS"
    (target / name).write_bytes(_json_bytes(value))
    rewrite(target, name, "net.evaluation")
    with pytest.raises(ValueError, match="net economic gate"):
        verify_zero_fee_export(target)


def test_rehashed_missing_net_annual_field_does_not_become_unverified_success(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    name = "net_evaluation.json"
    value = json.loads((target / name).read_text())
    del value["candidate"]["annual_returns"]["2023"]
    (target / name).write_bytes(_json_bytes(value))
    rewrite(target, name, "net.evaluation")
    with pytest.raises(ValueError, match="valid evaluation schema"):
        verify_zero_fee_export(target)


def test_rehashed_annual_comparison_inconsistent_with_account_is_rejected(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    name = "comparison.json"
    value = json.loads((target / name).read_text())
    year = value["annual"]["2023"]
    assert year["status"] == "AVAILABLE"
    year["zero_fee_candidate"] += .01
    year["zero_fee_excess"] = year["zero_fee_candidate"] - year["zero_fee_benchmark"]
    year["candidate_zero_minus_net"] = year["zero_fee_candidate"] - year["net_candidate"]
    (target / name).write_bytes(_json_bytes(value))
    rewrite(target, name, "comparison", update_summary=True)
    with pytest.raises(ValueError, match="annual result"):
        verify_zero_fee_export(target)


def test_rehashed_net_annual_forgery_disagrees_with_linked_evaluation(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    name = "comparison.json"
    value = json.loads((target / name).read_text())
    year = value["annual"]["2023"]
    assert year["status"] == "AVAILABLE"
    year["net_candidate"] += .01
    year["net_excess"] = year["net_candidate"] - year["net_benchmark"]
    year["candidate_zero_minus_net"] = year["zero_fee_candidate"] - year["net_candidate"]
    (target / name).write_bytes(_json_bytes(value))
    rewrite(target, name, "comparison", update_summary=True)
    with pytest.raises(ValueError, match="net annual result"):
        verify_zero_fee_export(target)


def test_rehashed_net_evaluation_link_cannot_disagree(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    receipt_path = target / "comparison_receipt.json"
    manifest_path = target / "manifest.json"
    receipt, manifest = json.loads(receipt_path.read_text()), json.loads(manifest_path.read_text())
    receipt["net_output_sha256"]["evaluation"] = "0" * 64
    receipt["metadata_sha256"] = _json_hash({key: receipt[key] for key in export_module._METADATA})
    receipt_path.write_bytes(_json_bytes(receipt))
    manifest["metadata_sha256"] = receipt["metadata_sha256"]
    manifest["receipt_sha256"] = _json_hash(receipt)
    manifest["files"]["comparison_receipt.json"] = _file_spec(receipt_path)
    manifest_path.write_bytes(_json_bytes(manifest))
    with pytest.raises(ValueError, match="linked net evaluation hash"):
        verify_zero_fee_export(target)


def test_rehashed_net_metadata_link_must_match_exported_research_receipt(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    receipt_path = target / "comparison_receipt.json"
    manifest_path = target / "manifest.json"
    receipt, manifest = json.loads(receipt_path.read_text()), json.loads(manifest_path.read_text())
    receipt["net_metadata_sha256"] = "0" * 64
    receipt["metadata_sha256"] = _json_hash({key: receipt[key] for key in export_module._METADATA})
    receipt_path.write_bytes(_json_bytes(receipt))
    manifest["metadata_sha256"] = receipt["metadata_sha256"]
    manifest["receipt_sha256"] = _json_hash(receipt)
    manifest["files"]["comparison_receipt.json"] = _file_spec(receipt_path)
    manifest_path.write_bytes(_json_bytes(manifest))
    with pytest.raises(ValueError, match="linked net research receipt"):
        verify_zero_fee_export(target)


def test_rehashed_net_membership_source_cannot_be_promoted(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    net_path = target / "net_research_receipt.json"
    receipt_path = target / "comparison_receipt.json"
    manifest_path = target / "manifest.json"
    net = json.loads(net_path.read_text())
    receipt, manifest = json.loads(receipt_path.read_text()), json.loads(manifest_path.read_text())
    net["membership_audit"]["source_completeness"] = "pass"
    net["output_sha256"]["asof.membership_audit"] = _json_hash(net["membership_audit"])
    net["metadata_sha256"] = _json_hash({key: net[key] for key in export_module._NET_METADATA})
    net_path.write_bytes(_json_bytes(net))
    receipt["net_output_sha256"] = net["output_sha256"]
    receipt["net_metadata_sha256"] = net["metadata_sha256"]
    receipt["net_receipt_sha256"] = _json_hash(net)
    receipt["output_sha256"]["net.research_receipt"] = _json_hash(net)
    receipt["metadata_sha256"] = _json_hash({key: receipt[key] for key in export_module._METADATA})
    receipt_path.write_bytes(_json_bytes(receipt))
    manifest["metadata_sha256"] = receipt["metadata_sha256"]
    manifest["receipt_sha256"] = _json_hash(receipt)
    for path in (net_path, receipt_path):
        manifest["files"][path.name] = _file_spec(path)
    manifest_path.write_bytes(_json_bytes(manifest))
    with pytest.raises(ValueError, match="linked net unverified evidence altered"):
        verify_zero_fee_export(target)


def test_unavailable_net_evaluation_does_not_claim_annual_validation(exported, tmp_path):
    target = tmp_path / "unknown"
    shutil.copytree(exported, target)
    evaluation_path = target / "net_evaluation.json"
    evaluation = json.loads(evaluation_path.read_text())
    evaluation["candidate"] = evaluation["benchmark"] = None
    evaluation["total_excess"] = evaluation["annual_excess"] = evaluation["passing_years"] = None
    evaluation["numeric_status"] = "UNKNOWN"
    evaluation_path.write_bytes(_json_bytes(evaluation))
    rewrite(target, "net_evaluation.json", "net.evaluation")
    comparison_path = target / "comparison.json"
    value = json.loads(comparison_path.read_text())
    value["net_numeric_status"] = "UNKNOWN"
    period = value["oos_2022_2025"]
    for key in ("net_candidate", "net_benchmark", "net_excess",
                "candidate_zero_minus_net", "benchmark_zero_minus_net"):
        period[key] = None
    period["status"] = "UNKNOWN"
    comparison_path.write_bytes(_json_bytes(value))
    rewrite(target, "comparison.json", "comparison", update_summary=True)
    receipt = verify_zero_fee_export(target)
    assert receipt["net_annual_2022_2025"] == "UNAVAILABLE_NOT_VERIFIED"
    assert receipt["net_annual_2005_2021"] == "UNAVAILABLE_NOT_VERIFIED"


def test_rehashed_provenance_promotion_is_still_rejected(exported, tmp_path):
    target = tmp_path / "forged"
    shutil.copytree(exported, target)
    name = "input_provenance.json"
    value = json.loads((target / name).read_text())
    value["status"] = "SOURCE_AUTHENTICATED_AND_ADMITTED"
    (target / name).write_bytes(_json_bytes(value))
    rewrite(target, name)
    with pytest.raises(ValueError, match="provenance"):
        verify_zero_fee_export(target)


def test_optional_synthetic_source_bundle_is_byte_bound_not_admitted(comparison, tmp_path):
    frames = dict(comparison.net_run.input_frames)
    frames["session_open_at"] = frames["session_open_at"].rename("session_open_at")
    source = tmp_path / "invented.bin"
    source.write_bytes(b"invented synthetic fixture; not a vendor source")
    bundle = tmp_path / "bundle"
    write_asof_bundle(bundle, frames, comparison.net_run.actions, kind="synthetic",
                      origin={"description": "synthetic", "version": "1",
                              "license_status": "synthetic", "uri": "local:synthetic"}, sources=[source])
    loaded, actions, _, _ = read_asof_bundle(bundle)
    source_run = run_asof_fixture(**loaded, corporate_actions=actions)
    value = run_zero_fee_comparison(source_run)
    target = tmp_path / "output"
    export_zero_fee_comparison(value, target, source_bundle=bundle)
    result = verify_zero_fee_export(target, source_bundle=bundle)
    assert result["status"] == "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED"
    assert result["source_bundle"] == "MATCHED_BYTES_ONLY_NOT_ADMITTED"
    assert not (target / "sources").exists()
    (bundle / "sources/0000.bin").write_bytes(b"changed")
    with pytest.raises(ValueError, match="mismatch"):
        verify_zero_fee_export(target, source_bundle=bundle)
