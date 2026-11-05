"""Read dated economic decisions separately from immutable model-ledger snapshots.

No orders, account mutation or automatic admission. Missing, changed or invalid
evidence cannot produce an admitted status.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ACCOUNTS = {
    "HK": ("hk_risk_momentum_validation_v1", "core_risk_adjusted_momentum_252_21"),
    "US": ("us_ark10_quality_validation_v1", "US-NEGACCR-EW-ARK10-FWD-v1"),
    "CRYPTO": ("crypto_btceth28_validation_v1", "core_spot_trend_28d"),
}
REQUIREMENTS = {"costed_evaluation", "independent_account", "sources_and_actions",
                "quantity_cost_cash_capacity", "economic_limitations", "forward_operation"}
KNOWN_HISTORY_BASIS = "REVIEWED_KNOWN_HISTORY_AND_EXECUTION"
UNVERIFIED_CLAIMS = ("historical_holdout_verified", "independent_oos_verified",
                     "prospective_profit_verified")


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def inside(base, relative):
    if Path(relative).is_absolute():
        raise ValueError("Expected a repository-relative evidence path")
    path = (base / relative).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError("Evidence path escapes its declared root")
    return path


def checked_decision(entry, *, root, repo, now):
    market = entry["market"]
    account_id, candidate = ACCOUNTS[market]
    path = inside(root / "admissions", entry["decision_file"])
    if digest(path) != entry["sha256"]:
        raise ValueError("Decision bytes differ from registry")
    decision = json.loads(path.read_text())
    if (decision["schema"] != "local-paper-economic-admission.v1"
            or decision["status"] != "PAPER_ADMITTED"
            or decision["scope"] != "LOCAL_MODEL_PAPER_ONLY"
            or decision["market"] != market
            or decision["account_id"] != account_id
            or decision["candidate"] != candidate):
        raise ValueError("Decision identity or permitted scope mismatch")
    if any(decision[key] is not False for key in
           ("orders_enabled", "production_eligible", "broker_order_endpoints_enabled")):
        raise ValueError("Local simulation decision cannot grant venue execution")
    effective = datetime.fromisoformat(decision["effective_at_utc"].replace("Z", "+00:00"))
    if effective.tzinfo is None or effective > now:
        raise ValueError("Admission is not yet effective")
    if set(decision["requirements"]) != REQUIREMENTS or any(
            item["satisfied_for_declared_scope"] is not True
            for item in decision["requirements"].values()):
        raise ValueError("Admission review is incomplete")
    if not decision["accepted_limitations"]:
        raise ValueError("No limitations review is recorded")
    bindings = decision["evidence_bindings"]
    policy_path = root / "runtime/validation_accounts" / account_id / "policy.json"
    engine_path = policy_path.with_name("engine.json")
    for required in (policy_path, engine_path):
        if str(required.relative_to(repo)) not in bindings:
            raise ValueError("Decision does not bind the actual account policy and engine")
    for relative, expected in bindings.items():
        if digest(inside(repo, relative)) != expected:
            raise ValueError(f"Admission evidence changed: {relative}")
    policy = json.loads(policy_path.read_text())
    if (policy["id"] != account_id or policy["candidate"] != candidate
            or policy["market"] != market or policy["orders_enabled"] is not False):
        raise ValueError("Current account differs from the admitted version")
    basis = decision.get("admission_basis", "DATED_ECONOMIC_REVIEW")
    claims = {}
    if basis == KNOWN_HISTORY_BASIS:
        if any(decision.get(key) is not False for key in UNVERIFIED_CLAIMS):
            raise ValueError("Known-history admission cannot certify holdout or prospective profit")
        amendment_path = decision["criterion_amendment"]
        if amendment_path not in bindings:
            raise ValueError("Criterion amendment is not bound to this decision")
        amendment = json.loads(inside(repo, amendment_path).read_text())
        if (amendment["schema"] != "local-paper-criterion-amendment.v1"
                or amendment["accepted"] is not True
                or market not in amendment["markets"]
                or amendment["scope"] != "LOCAL_MODEL_PAPER_ONLY"
                or amendment["admission_basis"] != KNOWN_HISTORY_BASIS
                or amendment["historical_holdout_requirement_waived_for_this_stage"] is not True
                or not amendment["user_message_verbatim"]
                or any(amendment.get(key) is not False for key in UNVERIFIED_CLAIMS)
                or any(amendment[key] is not False for key in
                       ("orders_enabled", "production_eligible", "broker_order_endpoints_enabled"))):
            raise ValueError("Limited admission has no matching explicit criterion amendment")
        recorded = datetime.fromisoformat(amendment["recorded_at_utc"].replace("Z", "+00:00"))
        if recorded.tzinfo is None or recorded > effective:
            raise ValueError("Admission predates its criterion amendment")
        if bindings.get(amendment["proposal_path"]) != amendment["proposal_sha256"]:
            raise ValueError("Criterion amendment does not bind the reviewed proposal")
        claims = {key: False for key in UNVERIFIED_CLAIMS}
    elif basis != "DATED_ECONOMIC_REVIEW":
        raise ValueError("Unrecognized admission basis")
    return {"status": "PAPER_ADMITTED", "account_id": account_id, "candidate": candidate,
            "decision_file": str(path), "decision_sha256": entry["sha256"],
            "effective_at_utc": effective.isoformat(), "scope": decision["scope"],
            "orders_enabled": False, "production_eligible": False,
            "admission_basis": basis, **claims,
            "evidence_label": ("Known historical replay and execution review; independent OOS unverified."
                               if basis == KNOWN_HISTORY_BASIS else "See dated economic review and its limitations."),
            "evidence_files_checked": len(bindings),
            "performance_meaning": "Admission to observe a local model; no claim of prospective profit or venue fills."}


def read_admissions(*, root=HERE, repo=REPO, now=None):
    root, repo = Path(root).resolve(), Path(repo).resolve()
    now = now or datetime.now(timezone.utc)
    markets = {market: {"status": "NOT_PROMOTED", "account_id": identity[0],
                        "candidate": identity[1], "orders_enabled": False}
               for market, identity in ACCOUNTS.items()}
    errors = []
    registry_path = root / "admissions/registry.json"
    if registry_path.exists():
        try:
            registry = json.loads(registry_path.read_text())
            if registry["schema"] != "local-paper-admission-registry.v1":
                raise ValueError("Unsupported admission registry")
            entries = registry["decisions"]
            keys = [entry["market"] for entry in entries]
            if len(keys) != len(set(keys)) or any(k not in ACCOUNTS for k in keys):
                raise ValueError("Duplicate or unknown market decision")
            for entry in entries:
                market = entry["market"]
                try:
                    markets[market] = checked_decision(entry, root=root, repo=repo, now=now)
                except (KeyError, TypeError, ValueError, OSError) as exc:
                    markets[market]["status"] = "ADMISSION_INVALID_NOT_ADMITTED"
                    errors.append({"market": market, "error": str(exc)})
        except (KeyError, TypeError, ValueError, OSError) as exc:
            errors.append({"market": None, "error": str(exc)})
    count = sum(value["status"] == "PAPER_ADMITTED" for value in markets.values())
    stage = ("PAPER_ADMITTED_ALL_MARKETS" if count == len(ACCOUNTS) else
             "PARTIALLY_PAPER_ADMITTED" if count else "NOT_PROMOTED")
    return {"checked_at_utc": now.isoformat(), "promotion": stage,
            "admitted_market_count": count, "required_market_count": len(ACCOUNTS),
            "markets": markets, "validation_errors": errors, "orders_enabled": False,
            "authority": "Dated economic decision plus unchanged evidence; frozen ledger creation-stage labels are not current admission decisions."}
