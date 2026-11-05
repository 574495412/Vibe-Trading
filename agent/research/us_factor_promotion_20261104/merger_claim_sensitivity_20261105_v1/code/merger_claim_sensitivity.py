"""Revalue the EXAS claim on a frozen historical execution path; never rerun trades."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import shutil


STRATEGIES = ("negaccr_equal_weight", "matched_target_gross_equal_weight")
HAIRCUTS = ("0", "0.25", "0.5", "1")
TOL = Decimal("1e-22")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def close(a, b):
    if abs(Decimal(a) - Decimal(b)) > TOL:
        raise ValueError(f"Arithmetic mismatch: {a} != {b}")


def metrics(rows, key, initial):
    peak = initial
    maximum = Decimal(0)
    periods = {}
    previous = initial
    for row in rows:
        value = Decimal(row[key])
        peak = max(peak, value)
        maximum = max(maximum, 1 - value / peak)
        year = row["date"][:4]
        if year not in periods:
            periods[year] = {"opening_value": str(previous), "first_date": row["date"]}
        periods[year].update(last_date=row["date"], end_value=str(value),
                             continuous_account_return=str(value / Decimal(periods[year]["opening_value"]) - 1))
        previous = value
    return {"sessions": len(rows), "end_value": str(previous),
            "return": str(previous / initial - 1), "max_close_drawdown": str(maximum),
            "continuous_subperiods": periods}


def run(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    verification = read(source / "persisted_verification_v2.json")
    if verification["status"] != "PASS_WITH_DECLARED_SCENARIO_LIMITS":
        raise ValueError("Historical source verification is not passing")
    registration = read(source / "registration.json")
    if sha(source / "registration.json") != verification["registration_sha256"]:
        raise ValueError("Historical registration changed")
    bindings = dict(registration["sources"])
    for name in ("registration.json", "persisted_verification_v2.json", "cash_merger_contract.json"):
        bindings[str(source / name)] = sha(source / name)
    for account in verification["accounts"]:
        for name, expected in account["artifact_sha256"].items():
            bindings[str(source / account["strategy"] / name)] = expected
    bindings[str(Path(__file__).resolve())] = sha(__file__)
    for path, expected in bindings.items():
        if sha(path) != expected:
            raise ValueError(f"Bound source changed: {path}")
    output.mkdir(parents=True, exist_ok=False)
    (output / "code").mkdir()
    shutil.copy2(__file__, output / "code" / Path(__file__).name)
    write(output / "registration.json", {
        "schema": "us-exas-frozen-path-valuation-sensitivity.v1",
        "actual_registered_at": datetime.now(timezone.utc).isoformat(),
        "source_directory": str(source), "sources": bindings, "haircuts": list(HAIRCUTS),
        "method": "Reduce only outstanding EXAS gross claim from original recognition onward; keep all trades, cash, positions and exit fee reserves unchanged.",
        "unseen_out_of_sample": False, "orders_enabled": False, "promotion": "NOT_PROMOTED",
        "limits": ["Valuation sensitivity on an already observed executed path, not a strategy rerun.",
                   "No hypothetical claim payment, reinvestment, broker credit or tax-rate claim.",
                   "100% haircut covers this asset only, not all portfolio risks or worst-case losses.",
                   "Reduced NAV changes exposure ratios; no claim that revised position sizes meet the original target budget."]})
    contract = read(source / "cash_merger_contract.json")
    recognition = datetime.fromisoformat(contract["recognized_at"])
    accounts = []
    with localcontext() as ctx:
        ctx.prec = 60
        for strategy in STRATEGIES:
            data = read(source / strategy / "events_and_snapshot.json")
            curve = read(source / strategy / "daily_curve.json")
            base = read(source / strategy / "summary.json")
            mergers = [e for e in data["events"] if e["kind"] == "cash_merger_entitlement"]
            if len(mergers) != 1:
                raise ValueError("Expected exactly one merger entitlement")
            event = mergers[0]
            if (event["symbol"] != "EXAS" or event["recognized_at"] != contract["recognized_at"]
                    or event["source_sha256"] != contract["completion_source_sha256"]):
                raise ValueError("Merger event differs from original contract")
            close(event["gross_per_share"], contract["gross_per_share"])
            amount = Decimal(event["eligible_quantity"]) * Decimal(event["gross_per_share"])
            claim = data["snapshot"]["receivables"][event["id"]]
            close(claim["amount"], amount)
            if claim["kind"] != "cash_merger_gross" or claim["due_at"] is not None or claim["spendable"]:
                raise ValueError("Original claim is not a nonspendable gross receivable")
            initial = Decimal(data["snapshot"]["policy"]["initial_cash"])
            dates = [row["date"] for row in curve]
            if dates != sorted(set(dates)) or len(dates) != 939:
                raise ValueError("Unexpected valuation calendar")
            for row in curve:
                claim_value = Decimal(row["receivables"]["cash_merger_gross"])
                close(claim_value, amount if row["date"] >= recognition.date().isoformat() else 0)
                close(row["nav"], Decimal(row["cash"]) + Decimal(row["market_value"])
                      + sum((Decimal(v) for v in row["receivables"].values()), Decimal(0)))
                close(row["nav_less_exit_fee_reserve"], Decimal(row["nav"]) - Decimal(row["exit_fee_reserve"]))
            scenarios = []
            for haircut in HAIRCUTS:
                h = Decimal(haircut)
                rows = []
                for row in curve:
                    impairment = h * Decimal(row["receivables"]["cash_merger_gross"])
                    value = Decimal(row["nav"]) - impairment
                    if value <= 0:
                        raise ValueError("Sensitivity NAV is nonpositive")
                    rows.append({"date": row["date"], "claim_impairment": str(impairment),
                                 "nav": str(value),
                                 "nav_less_exit_fee_reserve": str(value - Decimal(row["exit_fee_reserve"])),
                                 "gross_exposure": str(Decimal(row["market_value"]) / value)})
                filename = f"{strategy}_haircut_{haircut}.json"
                write(output / filename, rows)
                nav = metrics(rows, "nav", initial)
                reserve = metrics(rows, "nav_less_exit_fee_reserve", initial)
                if not h:
                    for key in ("return", "max_close_drawdown", "end_value"):
                        close(nav[key], base["trading_cost_net_NAV_including_gross_merger_claim"][key])
                        close(reserve[key], base["NAV_less_hypothetical_close_exit_fee_reserve"][key])
                    for year, values in nav["continuous_subperiods"].items():
                        close(values["continuous_account_return"], base["continuous_subperiods"][year]["continuous_account_return"])
                scenarios.append({"haircut": haircut, "daily_curve": filename, "daily_curve_sha256": sha(output / filename),
                                  "nav": nav, "nav_less_exit_fee_reserve": reserve,
                                  "maximum_close_gross_exposure": str(max(Decimal(r["gross_exposure"]) for r in rows)),
                                  "average_close_gross_exposure": str(sum(Decimal(r["gross_exposure"]) for r in rows) / len(rows)),
                                  "close_sessions_above_original_target_gross": sum(Decimal(r["gross_exposure"]) > Decimal("0.8") for r in rows)})
            accounts.append({"strategy": strategy, "initial_cash": str(initial), "gross_claim": str(amount),
                             "eligible_quantity": event["eligible_quantity"], "recognized_at": contract["recognized_at"],
                             "claim_fraction_of_original_end_nav": str(amount / Decimal(curve[-1]["nav"])),
                             "scenarios": scenarios})
    for path, expected in bindings.items():
        if sha(path) != expected:
            raise ValueError(f"Bound source changed during calculation: {path}")
    result = {"actual_completed_at": datetime.now(timezone.utc).isoformat(),
              "evidence_type": "FROZEN_PATH_CLAIM_VALUATION_SENSITIVITY_NOT_EXECUTION_RERUN",
              "registration_sha256": sha(output / "registration.json"), "accounts": accounts,
              "bound_files_unchanged": len(bindings), "orders_enabled": False, "promotion": "NOT_PROMOTED"}
    write(output / "summary.json", result)
    print(json.dumps({"output": str(output), "accounts": len(accounts), "scenarios": 8,
                      "daily_scenario_rows": 7512, "bound_files_unchanged": len(bindings)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    run(args.source, args.output)
