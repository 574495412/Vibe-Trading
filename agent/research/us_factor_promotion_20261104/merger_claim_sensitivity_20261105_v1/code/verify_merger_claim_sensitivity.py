"""Check saved valuation scenarios from cash/positions/claim components independently."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def equal(a, b):
    if abs(Decimal(a) - Decimal(b)) > Decimal("1e-20"):
        raise ValueError(f"Saved arithmetic mismatch: {a}, {b}")


def verify(root):
    root = Path(root).resolve()
    registration = read(root / "registration.json")
    result = read(root / "summary.json")
    if result["registration_sha256"] != sha(root / "registration.json"):
        raise ValueError("Registration changed")
    for path, expected in registration["sources"].items():
        if sha(Path(path)) != expected:
            raise ValueError(f"Changed frozen source: {path}")
    source = Path(registration["source_directory"])
    checked_rows = 0
    with localcontext() as ctx:
        ctx.prec = 50
        for account in result["accounts"]:
            original = read(source / account["strategy"] / "daily_curve.json")
            events = read(source / account["strategy"] / "events_and_snapshot.json")["events"]
            merger, = [e for e in events if e["kind"] == "cash_merger_entitlement"]
            claim = Decimal(merger["eligible_quantity"]) * Decimal(merger["gross_per_share"])
            recognized = datetime.fromisoformat(merger["recognized_at"])
            equal(account["gross_claim"], claim)
            equal(account["claim_fraction_of_original_end_nav"], claim / Decimal(original[-1]["nav"]))
            initial = Decimal(account["initial_cash"])
            if [x["haircut"] for x in account["scenarios"]] != ["0", "0.25", "0.5", "1"]:
                raise ValueError("Scenario list changed")
            for scenario in account["scenarios"]:
                path = root / scenario["daily_curve"]
                if sha(path) != scenario["daily_curve_sha256"]:
                    raise ValueError("Saved curve changed")
                saved = read(path)
                if len(saved) != len(original):
                    raise ValueError("Missing valuation dates")
                h = Decimal(scenario["haircut"])
                values, exits, exposures = [], [], []
                for base, row in zip(original, saved):
                    if row["date"] != base["date"]:
                        raise ValueError("Date ordering changed")
                    outstanding = claim if base["date"] >= recognized.date().isoformat() else Decimal(0)
                    non_merger = sum((Decimal(v) for k, v in base["receivables"].items()
                                      if k != "cash_merger_gross"), Decimal(0))
                    nav = Decimal(base["cash"]) + Decimal(base["market_value"]) + non_merger + (1 - h) * outstanding
                    exit_nav = nav - Decimal(base["exit_fee_reserve"])
                    exposure = Decimal(base["market_value"]) / nav
                    equal(row["claim_impairment"], h * outstanding)
                    equal(row["nav"], nav)
                    equal(row["nav_less_exit_fee_reserve"], exit_nav)
                    equal(row["gross_exposure"], exposure)
                    values.append(nav)
                    exits.append(exit_nav)
                    exposures.append(exposure)
                    checked_rows += 1
                for key, series in (("nav", values), ("nav_less_exit_fee_reserve", exits)):
                    metrics = scenario[key]
                    equal(metrics["end_value"], series[-1])
                    equal(metrics["return"], (series[-1] - initial) / initial)
                    # Prefix-peak ratios include the pre-first-trade starting capital.
                    max_dd = max((max([initial] + series[:i + 1]) - value)
                                 / max([initial] + series[:i + 1]) for i, value in enumerate(series))
                    equal(metrics["max_close_drawdown"], max_dd)
                    previous = initial
                    compounded = Decimal(1)
                    for year in sorted({r["date"][:4] for r in original}):
                        indexes = [i for i, row in enumerate(original) if row["date"].startswith(year)]
                        endpoint = series[indexes[-1]]
                        annual = endpoint / previous - 1
                        period = metrics["continuous_subperiods"][year]
                        equal(period["opening_value"], previous)
                        equal(period["end_value"], endpoint)
                        equal(period["continuous_account_return"], annual)
                        compounded *= 1 + annual
                        previous = endpoint
                    equal(compounded - 1, metrics["return"])
                equal(scenario["maximum_close_gross_exposure"], max(exposures))
                equal(scenario["average_close_gross_exposure"], sum(exposures) / len(exposures))
                if scenario["close_sessions_above_original_target_gross"] != sum(x > Decimal("0.8") for x in exposures):
                    raise ValueError("Exposure diagnostic mismatch")
    receipt = {"actual_completed_at": datetime.now(timezone.utc).isoformat(),
               "status": "PASS_FROZEN_PATH_VALUATION_ARITHMETIC_ONLY", "independent_components": True,
               "verified_scenario_rows": checked_rows, "verified_bound_source_files": len(registration["sources"]),
               "summary_sha256": sha(root / "summary.json"), "verifier_sha256": sha(Path(__file__)),
               "orders_enabled": False, "promotion": "NOT_PROMOTED",
               "limits": "Same source observations; verifies saved arithmetic, not source authenticity, new fills, OOS or admission."}
    (root / "persisted_verification.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    verify(parser.parse_args().directory)
