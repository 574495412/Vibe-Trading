"""An admission view must not silently promote invalid or different accounts."""
from datetime import datetime, timezone
import json

from research.cross_market_promotion_20261104.paper_admission import (
    ACCOUNTS, REQUIREMENTS, digest, read_admissions,
)


NOW = datetime(2026, 11, 5, tzinfo=timezone.utc)


def fixture(tmp_path):
    root = tmp_path / "agent/research/cross_market_promotion_20261104"
    directory = root / "admissions"
    directory.mkdir(parents=True)
    account, candidate = ACCOUNTS["HK"]
    live = root / "runtime/validation_accounts" / account
    live.mkdir(parents=True)
    (live / "policy.json").write_text(json.dumps({"id": account, "candidate": candidate,
                                                "market": "HK", "orders_enabled": False}))
    (live / "engine.json").write_text('{"test_fixture": true}')
    proof = tmp_path / "proof.json"
    proof.write_text('{"test_fixture": true}')
    decision = {"schema": "local-paper-economic-admission.v1", "market": "HK", "account_id": account,
                "candidate": candidate, "status": "PAPER_ADMITTED", "scope": "LOCAL_MODEL_PAPER_ONLY",
                "effective_at_utc": "2026-11-04T20:00:00+00:00", "orders_enabled": False,
                "production_eligible": False, "broker_order_endpoints_enabled": False,
                "requirements": {key: {"satisfied_for_declared_scope": True} for key in REQUIREMENTS},
                "accepted_limitations": ["Synthetic test decision; never actual economic admission."],
                "evidence_bindings": {str(p.relative_to(tmp_path)): digest(p)
                                      for p in [live / "policy.json", live / "engine.json", proof]}}
    return root, decision, proof


def seal(root, decision):
    path = root / "admissions/test_decision.json"
    path.write_text(json.dumps(decision))
    (root / "admissions/registry.json").write_text(json.dumps({
        "schema": "local-paper-admission-registry.v1", "decisions": [
            {"market": "HK", "decision_file": path.name, "sha256": digest(path)}]}))


def test_only_reviewed_market_is_admitted_and_account_not_mutated(tmp_path):
    root, decision, _ = fixture(tmp_path)
    original = dict(decision["evidence_bindings"])
    seal(root, decision)
    state = read_admissions(root=root, repo=tmp_path, now=NOW)
    assert state["promotion"] == "PARTIALLY_PAPER_ADMITTED"
    assert state["admitted_market_count"] == 1
    assert state["markets"]["US"]["status"] == "NOT_PROMOTED"
    assert state["markets"]["CRYPTO"]["status"] == "NOT_PROMOTED"
    assert all(digest(tmp_path / path) == expected for path, expected in original.items())
    assert not state["orders_enabled"]


def test_missing_registry_does_not_admit(tmp_path):
    root, _, _ = fixture(tmp_path)
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0


def test_changed_evidence_invalidates_admission(tmp_path):
    root, decision, proof = fixture(tmp_path)
    seal(root, decision)
    proof.write_text('{"changed": true}')
    state = read_admissions(root=root, repo=tmp_path, now=NOW)
    assert state["markets"]["HK"]["status"] == "ADMISSION_INVALID_NOT_ADMITTED"
    assert state["admitted_market_count"] == 0


def test_changed_decision_without_registry_update_is_not_admitted(tmp_path):
    root, decision, _ = fixture(tmp_path)
    seal(root, decision)
    (root / "admissions/test_decision.json").write_text('{}')
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0


def test_incomplete_review_and_real_orders_and_future_date_rejected(tmp_path):
    root, decision, _ = fixture(tmp_path)
    for key, value in [("orders_enabled", True), ("production_eligible", True),
                       ("broker_order_endpoints_enabled", True),
                       ("effective_at_utc", "2027-01-01T00:00:00+00:00"),
                       ("requirements", {}), ("scope", "LIVE")]:
        changed = dict(decision)
        changed[key] = value
        seal(root, changed)
        assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0


def test_wrong_account_and_duplicate_registry_rejected(tmp_path):
    root, decision, _ = fixture(tmp_path)
    decision["account_id"] = ACCOUNTS["US"][0]
    seal(root, decision)
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0
    path = root / "admissions/registry.json"
    value = json.loads(path.read_text())
    value["decisions"] *= 2
    path.write_text(json.dumps(value))
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0


def test_path_escape_and_missing_engine_binding_rejected(tmp_path):
    root, decision, _ = fixture(tmp_path)
    missing = dict(decision)
    missing["evidence_bindings"] = {p: v for p, v in decision["evidence_bindings"].items()
                                     if not p.endswith("engine.json")}
    seal(root, missing)
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0
    decision["evidence_bindings"]["../outside.json"] = "0" * 64
    seal(root, decision)
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 0


def test_status_keeps_admission_separate_from_missing_process(tmp_path, monkeypatch, capsys):
    from research.cross_market_promotion_20261104 import status
    root, decision, _ = fixture(tmp_path)
    seal(root, decision)
    monkeypatch.setattr(status, "HERE", root)
    class Clock:
        @staticmethod
        def now(tz):
            return NOW
    monkeypatch.setattr(status, "datetime", Clock)
    status.main()
    result = json.loads(capsys.readouterr().out)
    assert result["process_state"] == "NOT_STARTED"
    assert result["promotion"] == "PARTIALLY_PAPER_ADMITTED"
    assert result["economic_admission"]["admitted_market_count"] == 1
    assert result["orders_enabled"] is False
