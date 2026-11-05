"""An admission view must not silently promote invalid or different accounts."""
from datetime import datetime, timezone
from copy import deepcopy
import json

from research.cross_market_promotion_20261104.paper_admission import (
    ACCOUNTS, REQUIREMENTS, KNOWN_HISTORY_BASIS, UNVERIFIED_CLAIMS, digest, read_admissions,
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


def all_market_fixture(tmp_path):
    root, hk, proof = fixture(tmp_path)
    amendment = {"schema": "local-paper-criterion-amendment.v1", "accepted": True,
                 "markets": ["US", "CRYPTO"], "scope": "LOCAL_MODEL_PAPER_ONLY",
                 "admission_basis": KNOWN_HISTORY_BASIS,
                 "historical_holdout_requirement_waived_for_this_stage": True,
                 "user_message_verbatim": "Synthetic test authorization",
                 "recorded_at_utc": "2026-11-04T19:59:00+00:00",
                 "proposal_path": str(proof.relative_to(tmp_path)), "proposal_sha256": digest(proof),
                 "orders_enabled": False, "production_eligible": False,
                 "broker_order_endpoints_enabled": False, **{key: False for key in UNVERIFIED_CLAIMS}}
    amendment_path = tmp_path / "criterion_amendment.json"
    amendment_path.write_text(json.dumps(amendment))
    decisions = {"HK": hk}
    for market in ("US", "CRYPTO"):
        account, candidate = ACCOUNTS[market]
        live = root / "runtime/validation_accounts" / account
        live.mkdir(parents=True)
        policy_path = live / "policy.json"
        engine_path = live / "engine.json"
        policy_path.write_text(json.dumps({"id": account, "candidate": candidate,
                                          "market": market, "orders_enabled": False}))
        engine_path.write_text('{"test_fixture": true}')
        decisions[market] = {**deepcopy(hk), "market": market, "account_id": account,
                             "candidate": candidate, "admission_basis": KNOWN_HISTORY_BASIS,
                             "criterion_amendment": str(amendment_path.relative_to(tmp_path)),
                             **{key: False for key in UNVERIFIED_CLAIMS},
                             "evidence_bindings": {str(p.relative_to(tmp_path)): digest(p)
                                                   for p in [proof, amendment_path, policy_path, engine_path]}}
    return root, decisions, amendment_path


def seal_all(root, decisions):
    entries = []
    for market, decision in decisions.items():
        path = root / "admissions" / (market + ".json")
        path.write_text(json.dumps(decision))
        entries.append({"market": market, "decision_file": path.name, "sha256": digest(path)})
    (root / "admissions/registry.json").write_text(json.dumps({
        "schema": "local-paper-admission-registry.v1", "decisions": entries}))


def test_all_markets_admitted_without_upgrading_evidence_or_changing_policies(tmp_path):
    root, decisions, _ = all_market_fixture(tmp_path)
    seal_all(root, decisions)
    state = read_admissions(root=root, repo=tmp_path, now=NOW)
    assert state["promotion"] == "PAPER_ADMITTED_ALL_MARKETS"
    assert state["admitted_market_count"] == 3 and not state["validation_errors"]
    for market in ("US", "CRYPTO"):
        assert state["markets"][market]["admission_basis"] == KNOWN_HISTORY_BASIS
        assert all(state["markets"][market][key] is False for key in UNVERIFIED_CLAIMS)
        assert all(digest(tmp_path / path) == expected
                   for path, expected in decisions[market]["evidence_bindings"].items())
    assert state["orders_enabled"] is False


def test_limited_decision_cannot_upgrade_claims_or_drop_amendment_binding(tmp_path):
    root, original, amendment = all_market_fixture(tmp_path)
    for key in UNVERIFIED_CLAIMS:
        changed = deepcopy(original)
        changed["US"][key] = True
        seal_all(root, changed)
        state = read_admissions(root=root, repo=tmp_path, now=NOW)
        assert state["markets"]["US"]["status"] == "ADMISSION_INVALID_NOT_ADMITTED"
        assert state["admitted_market_count"] == 2
    changed = deepcopy(original)
    del changed["US"]["evidence_bindings"][str(amendment.relative_to(tmp_path))]
    seal_all(root, changed)
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 2


def test_declined_or_late_or_different_scope_amendment_does_not_authorize(tmp_path):
    root, original, path = all_market_fixture(tmp_path)
    auth = json.loads(path.read_text())
    for key, value in [("accepted", False), ("scope", "LIVE"), ("markets", []),
                       ("orders_enabled", True), ("user_message_verbatim", ""),
                       ("recorded_at_utc", "2026-11-04T21:00:00+00:00"),
                       ("historical_holdout_requirement_waived_for_this_stage", False),
                       ("proposal_sha256", "0" * 64)]:
        path.write_text(json.dumps({**auth, key: value}))
        decisions = deepcopy(original)
        for market in ("US", "CRYPTO"):
            decisions[market]["evidence_bindings"][str(path.relative_to(tmp_path))] = digest(path)
        seal_all(root, decisions)
        state = read_admissions(root=root, repo=tmp_path, now=NOW)
        assert state["admitted_market_count"] == 1
        assert state["markets"]["HK"]["status"] == "PAPER_ADMITTED"


def test_prepared_proposal_is_not_active_admission(tmp_path):
    root, decisions, _ = all_market_fixture(tmp_path)
    decisions["US"]["status"] = "PROPOSED_ONLY_NOT_ADMITTED"
    decisions["CRYPTO"]["status"] = "PROPOSED_ONLY_NOT_ADMITTED"
    seal_all(root, decisions)
    assert read_admissions(root=root, repo=tmp_path, now=NOW)["admitted_market_count"] == 1
