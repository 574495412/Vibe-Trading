"""Independent accounting reconciliation of native artifacts, not a simulator.

No signals, targeting, sizing, allocation or hypothetical fills are generated.
Only recorded native fills/action entitlements are summed and marked to check
that the native account curve and settled-cash evidence are internally sound.
"""

from pathlib import Path
from collections import defaultdict
import argparse
import hashlib
import json
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, x):
    p.write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def verify_account(row):
    run = Path(row["run_dir"])
    config = read(run / "config.json")
    receipt = read(run / "backtest_tool_receipt.json")
    benches = read(run / "bench_readback.json")
    prov = read(run / "research_provenance.json")
    assert sha(run / "config.json") == prov["config_sha256"]
    assert sha(run / "code/signal_engine.py") == prov["signal_sha256"]
    assert sha(run / "data_bridge.yaml") == prov["bridge_sha256"]
    assert sha(HERE / "protocol.json") == prov["protocol_sha256"]
    assert sha(HERE / "prepared.json") == prov["prepared_sha256"]
    for path, expected in prov["source_sha256"].items():
        assert sha(HERE.parents[2] / path) == expected, path
    if row["status"] != "ok":
        assert not benches and row["bench"]["status"] == "skipped"
        assert not (run / "artifacts" / "metrics.csv").exists()
        text = receipt.get("stderr", "") + "\n" + receipt.get("stdout", "")
        reasons = [line for line in text.splitlines() if line.startswith(("ValueError:", "RuntimeError:"))]
        return {
            **row,
            "complete": False,
            "failure_reason": reasons[-1] if reasons else receipt.get("error", "inspect logs"),
            "promotion_eligible": False,
        }
    assert len(benches) == 1 and benches[0]["test_start"] == "2023-01-03" and benches[0]["test_end"] == "2026-09-30"
    out = run / "artifacts"
    eq = pd.read_csv(out / "equity.csv", index_col=0, parse_dates=True)
    assert str(eq.index[0].date()) == "2023-01-03" and str(eq.index[-1].date()) == "2026-09-30"
    metrics = pd.read_csv(out / "metrics.csv").iloc[0].to_dict()
    targets = pd.read_csv(out / "target_positions.csv", index_col=0, parse_dates=True)
    frozen = read(HERE / "inputs/decisions.json")
    target_checks = 0
    for decision in frozen.values():
        at = pd.Timestamp(decision["execution_session"])
        weights = decision["allocations"][row["name"]]["weights"]
        for symbol in targets.columns:
            expected = float(weights.get(symbol[:-3], 0))
            assert abs(float(targets.loc[at, symbol]) - expected) < 1e-9, (
                row["key"],
                at,
                symbol,
                "shifted target mismatch",
            )
            target_checks += 1
    fill_rows = [json.loads(line) for line in (out / "fills.jsonl").read_text().splitlines()]
    fills = defaultdict(list)
    for f in fill_rows:
        fills[f["timestamp"][:10]].append(f)
    actions = defaultdict(list)
    for a in read(out / "corporate_action_journal.json"):
        actions[a["processed_session"]].append(a)
    prices = {s: pd.read_csv(out / f"ohlcv_{s}.csv", index_col=0, parse_dates=True) for s in config["codes"]}
    cash_journal = {r["date"]: r for r in read(out / "cash_account_journal.json")}
    held = defaultdict(float)
    cash = 10000.0
    claims = []
    errors = []
    cash_errors = []
    fees = 0.0
    modeled_fractional_disposals = 0
    totaldiv = 0.0
    gross = []
    settlement = pd.to_datetime(config["us_settlement_dates"])

    def due(day):
        dates = settlement[settlement > pd.Timestamp(day)]
        return str(dates[1 if day < "2024-05-28" else 0].date())

    def accrue(amount, pay):
        nonlocal cash
        if pay is None and config["us_unknown_cash_claim_value"] == "zero":
            amount = 0.0
        cash += amount
        claims.append((pay, amount))

    for ts, e in eq.iterrows():
        day = str(ts.date())
        for a in actions[day]:
            s = a["symbol"]
            q = held[s]
            assert abs(q - a["held_size"]) < 1e-6, (s, day, q, a["held_size"])
            if a["kind"] == "dividend":
                accrue(q * float(a["amount"]), a.get("pay_date"))
                totaldiv += q * float(a["amount"])
            elif a["kind"] == "split":
                held[s] *= float(a["ratio"])
                if a.get("fractional_size"):
                    held[s] -= a["fractional_size"]
                    amount = a["fractional_size"] * a["modeled_fractional_price"] - a["modeled_fractional_fee"]
                    accrue(amount, due(day))
                    fees += a["modeled_fractional_fee"]
            else:
                if a["kind"] == "merger":
                    held[s] = 0
                if a.get("child"):
                    held[a["child"]] += q * float(a["ratio"])
                if float(a.get("amount", 0)):
                    accrue(q * float(a["amount"]), a.get("pay_date"))
        for f in fills[day]:
            s = f["symbol"]
            q = f["signed_quantity"]
            if abs(q - round(q)) >= 1e-8:
                # Whole-share orders exclude the frozen corporate-action disposal
                # model. Independently reconstructed entitlements must explain it.
                assert q < 0 and abs(held[s] - round(held[s])) >= 1e-8
                assert abs(held[s] + q - round(held[s] + q)) < 1e-8
                modeled_fractional_disposals += 1
            mark_column = "close" if f["reason"] == "end_of_backtest" else "open"
            raw_price = float(prices[s].loc[ts, mark_column])
            expected_price = raw_price * (1 + np.sign(q) * config["slippage_us"])
            assert abs(f["execution_price"] - expected_price) < 1e-6, (day, s, "slippage mismatch")
            notional = q * f["execution_price"]
            fee = f["fee"]
            assert abs(abs(notional) - f["notional"]) < 1e-6
            expectedfee = max(abs(notional) * config["us_commission"], config["us_minimum_fee"])
            assert abs(expectedfee - fee) < 1e-6, (day, s, fee, expectedfee)
            if q > 0:
                unavailable = sum(amount for pay, amount in claims if pay is None or day <= pay)
                assert cash - unavailable + 1e-6 >= notional + fee, (s, day, "overspent settled cash")
            else:
                claims.append((due(day), -notional - fee))
            cash -= notional + fee
            held[s] += q
            fees += fee
            assert held[s] >= -1e-6
        marks = sum(q * float(prices[s].loc[ts, "close"]) for s, q in held.items() if q > 1e-8)
        value = cash + marks
        errors.append(abs(value - e.equity))
        gross.append(marks / value)
        # Terminal native liquidation occurs after its daily cash snapshot.
        if ts != eq.index[-1]:
            unavailable = sum(amount for pay, amount in claims if pay is None or day <= pay)
            j = cash_journal[day]
            cash_errors.extend(
                [abs(cash - j["capital_including_claims"]), abs(cash - unavailable - j["available_cash"])]
            )
    assert max(errors) < 1e-5, (row["key"], max(errors))
    assert max(cash_errors, default=0) < 1e-5, (row["key"], max(cash_errors))
    final = float(eq.equity.iloc[-1])
    total = final / 10000 - 1
    assert abs(metrics["total_return"] - total) < 2e-6
    # Native annual_return uses observation-count/252, retained separately.
    calendar_years = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (final / 10000) ** (1 / calendar_years) - 1
    blocks = {}
    for name, start, end in [
        ("development", "2023-01-03", "2024-12-31"),
        ("validation", "2025-01-01", "2025-12-31"),
        ("seen_holdout", "2026-01-01", "2026-09-30"),
    ]:
        subset = eq.loc[start:end]
        before = eq.loc[eq.index < pd.Timestamp(start)]
        seed = float(before.equity.iloc[-1]) if len(before) else 10000.0
        blocks[name] = float(subset.equity.iloc[-1] / seed - 1)
    return {
        **row,
        "complete": True,
        "final_value": final,
        "total_return": total,
        "calendar_cagr": cagr,
        "native_annual_return": float(metrics["annual_return"]),
        "max_drawdown": float(metrics["max_drawdown"]),
        "sharpe": float(metrics["sharpe"]),
        "fees": fees,
        "gross_dividend_entitlement": totaldiv,
        "average_gross": float(np.mean(gross)),
        "fill_count": len(fill_rows),
        "modeled_fractional_disposals": modeled_fractional_disposals,
        "equity_rows": len(eq),
        "target_cells_checked": target_checks,
        "max_nav_error": max(errors),
        "max_cash_error": max(cash_errors, default=0),
        "blocks": blocks,
        "promotion_eligible": False,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    args = ap.parse_args()
    rows = read(HERE / "runtime" / args.batch / "accounts.json")
    results = [verify_account(r) for r in rows]
    controls = {(r["name"], r["cost"], r["claim"]): r for r in results if r["complete"]}
    for r in results:
        spy = controls.get(("SPY", r["cost"], r["claim"]))
        if r["complete"] and spy:
            r["cagr_minus_spy"] = r["calendar_cagr"] - spy["calendar_cagr"]
            r["seen_holdout_minus_spy"] = r["blocks"]["seen_holdout"] - spy["blocks"]["seen_holdout"]
    save(
        HERE / f"verification_{args.batch}.json",
        {
            "accounts": results,
            "complete": sum(r["complete"] for r in results),
            "failed": sum(not r["complete"] for r in results),
            "all_complete_nav_and_cash_reconciled": True,
            "promotion_eligible": False,
        },
    )
    print(
        json.dumps(
            [
                {k: r[k] for k in ["key", "complete", "calendar_cagr", "cagr_minus_spy", "failure_reason"] if k in r}
                for r in results
            ],
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
