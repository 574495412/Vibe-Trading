"""Reconcile actual native fixtures, legacy financial bytes and SQLite benches.

This reads actual fills; it never chooses trades or generates another account.
Fixture dividend expectations are hand-specified independently of the new book.
"""
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

import pandas as pd

from common import HERE, read, save, sha


def fixture_amount(key, day):
    if day < "2025-01-06":
        return 0.
    if "late_notice_zero" in key and day <= "2025-01-09":
        return 0.
    if "_HKD_" in key:
        return 18.
    if "_CNY_" in key:
        return {"2025-01-06": 19.44, "2025-01-07": 19.62}.get(day, 19.8)
    return {"2025-01-06": 70.2, "2025-01-07": 72., "2025-01-08": 71.1}.get(day, 73.8)


def fixture_audit(row, case):
    run = Path(row["run_dir"])
    config = read(run / "config.json")
    directory = run / "artifacts"
    equity = pd.read_csv(directory / "equity.csv", index_col=0, parse_dates=True)
    fills = [json.loads(line) for line in (directory / "fills.jsonl").read_text().splitlines() if line]
    frames = {source["symbol"]: pd.read_csv(source["path"], index_col=0, parse_dates=True) for source in case["bridge"]["sources"]}
    journals = {j["date"]: j for j in read(directory / "cash_account_journal.json")}
    marks = read(directory / "timed_dividend_journal.json")
    claims = read(directory / "timed_dividend_claims.json")
    receivables = read(directory / "cash_receivables.json")
    assert len(claims) == 1 and claims[0]["quantity"] == 10 and claims[0]["settled"]
    actual_claim = receivables[claims[0]["receivable_index"]]
    assert actual_claim["date"] == "2025-01-10"
    assert abs(actual_claim["amount"] - fixture_amount(row["key"], "2025-01-20")) < 1e-8
    cash, dividend, fees = 1000., 0., 0.
    positions = defaultdict(float)
    sale_claims, nav_errors, cash_errors, rows = [], [], [], []
    settlement = config["hk_settlement_dates"]
    for timestamp, nav in equity.iterrows():
        day = str(timestamp.date())
        new_dividend = fixture_amount(row["key"], day)
        cash += new_dividend - dividend
        dividend = new_dividend
        div_locked = dividend if day <= "2025-01-10" else 0.
        day_fills = [f for f in fills if f["timestamp"][:10] == day]
        for fill in day_fills:
            quantity, price, fee = fill["signed_quantity"], fill["execution_price"], fill["fee"]
            assert abs(quantity - round(quantity)) < 1e-8 and fee == 0
            locked_sales = sum(amount for due, amount in sale_claims if day <= due)
            available = cash - locked_sales - div_locked
            if quantity > 0:
                assert quantity * price + fee <= available + 1e-7
            else:
                due = settlement[settlement.index(day) + 2]
                sale_claims.append((due, -quantity * price - fee))
            cash -= quantity * price + fee
            fees += fee
            positions[fill["symbol"]] += quantity
            assert positions[fill["symbol"]] >= -1e-8
        held_mark = sum(q * frames[s].loc[timestamp, "close"] for s, q in positions.items())
        nav_errors.append(abs(cash + held_mark - nav.equity))
        locked_sales = sum(amount for due, amount in sale_claims if day <= due)
        available = cash - locked_sales - div_locked
        if timestamp != equity.index[-1]:  # native terminal liquidation is after the daily cash journal
            cash_errors += [abs(cash - journals[day]["capital_including_claims"]), abs(available - journals[day]["available_cash"])]
        rows.append({"key": row["key"], "date": day, "native_equity": nav.equity,
                     "reconciled_equity": cash + held_mark, "cash_including_claims": cash,
                     "available_after_actual_fills": available, "dividend_receivable_mark": dividend})
    assert max(nav_errors) < 1e-7 and max(cash_errors) < 1e-7
    assert all(abs(q) < 1e-8 for q in positions.values()) and fees == 0
    buys = [f for f in fills if f["symbol"] == "0001.HK" and f["signed_quantity"] > 0]
    assert buys and buys[0]["timestamp"][:10] == "2025-01-13"
    assert buys[0]["signed_quantity"] == (7 if "_USD_" in row["key"] else 1)
    assert any(due == "2025-01-14" for due, _ in sale_claims)
    assert marks[-1]["date"] == "2025-01-13" and marks[-1]["released"]
    for mark in marks:
        day = mark["date"]
        assert abs(mark["amount_hkd"] - fixture_amount(row["key"], day)) < 1e-8
        if "fx_known_date" in mark:
            assert mark["fx_known_date"] < day
        if "conversion_known_date" in mark:
            assert mark["conversion_known_date"] < day
    save(run / "technical_reconciliation.json", {"rows": rows, "max_nav_error": max(nav_errors),
         "max_cash_error": max(cash_errors), "all_actual_buys_funded_by_observed_available_cash": True,
         "first_second_asset_buy": {k: buys[0][k] for k in ["timestamp", "signed_quantity", "execution_price"]},
         "dividend_mark_source": "hand-specified fixture expectations, not TimedDividends.mark",
         "no_hypothetical_trades_or_counterfactual_returns": True})
    return {"key": row["key"], "nav_rows": len(equity), "fills": len(fills),
            "max_nav_error": max(nav_errors), "max_cash_error": max(cash_errors),
            "first_paid_dividend_funded_buy_date": buys[0]["timestamp"][:10]}, rows


def main():
    p, result = read(HERE / "protocol.json"), read(HERE / "results.json")
    accounts = result["accounts"]
    assert len(accounts) == 20 and len({r["key"] for r in accounts}) == 20
    cases = {r["key"]: r for r in p["cases"]}
    db = HERE / "runtime/accounts_v1/strategy_store.db"
    connection = sqlite3.connect(db)
    controls, fixtures, chart_rows = [], [], []
    for row in accounts:
        assert row["status"] == "ok" and row["bench"]["status"] == "recorded"
        assert row["bench_rows"] == row["detail_bench_rows"] == 1 and row["lifecycle_status"] == "disabled"
        bench = connection.execute("select artifact_id,bench_type,run_dir from bench_history where artifact_id=?", [row["artifact_id"]]).fetchall()
        assert len(bench) == 1 and bench[0] == (row["artifact_id"], "initial", row["run_dir"])
        run = Path(row["run_dir"])
        assert read(run / "state.json")["status"] == "success"
        assert (run / "run_card.json").exists() and (run / "artifacts/metrics.csv").exists()
        provenance = read(run / "research_provenance.json")
        for key, file in [("config_sha256", run / "config.json"), ("signal_sha256", run / "code/signal_engine.py"), ("bridge_sha256", run / "data_bridge.yaml")]:
            assert provenance[key] == sha(file)
        if row["kind"] == "legacy_replication":
            parity = {name: sha(run / "artifacts" / name) == sha(Path(cases[row["key"]]["parent_run_dir"]) / "artifacts" / name)
                      for name in p["financial_parity_files"]}
            assert all(parity.values()) and parity == row["parity"]
            assert not (run / "artifacts/timed_dividend_journal.json").exists()
            controls.append({"key": row["key"], "byte_parity_files": len(parity)})
        else:
            summary, rows = fixture_audit(row, cases[row["key"]])
            fixtures.append(summary)
            chart_rows.extend(rows)
    assert len(controls) == 16 and len(fixtures) == 4
    for file, digest in {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}.items():
        assert sha(file) == digest, file
    connection.close()
    pd.DataFrame(chart_rows).to_csv(HERE / "technical_chart_rows.csv", index=False)
    save(HERE / "validation.json", {"created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS_TECHNICAL_ONLY", "actual_native_benches": len(accounts),
        "actual_SQLite_bench_rows_read": len(accounts), "legacy_controls": controls,
        "legacy_financial_byte_comparisons": sum(r["byte_parity_files"] for r in controls),
        "technical_fixture_audits": fixtures, "technical_nav_rows": len(chart_rows),
        "new_investment_candidates": 0, "artifacts_disabled": len(accounts), "source_input_protected_hashes_unchanged": True,
        "historical_dividend_data_admission": "NOT_ADMITTED", "causal_total_return_feature_repair": "NOT_IMPLEMENTED",
        "corrected_historical_profit_and_win": "UNKNOWN", "independent_profit_validation": False,
        "technical_rows_sha256": sha(HERE / "technical_chart_rows.csv")})
    print("PASS: 20 actual benches, 128 legacy financial comparisons, 4 native fixture ledger audits")


if __name__ == "__main__":
    main()
