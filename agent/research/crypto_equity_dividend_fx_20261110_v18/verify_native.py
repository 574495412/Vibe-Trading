"""Reconcile actual native fills/cash with source-derived per-share expectations."""
from datetime import date
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def audit(row, case, coverage):
    run = Path(row["run_dir"])
    config = read(run / "config.json")
    event = config["hk_corporate_actions"][0]
    directory = run / "artifacts"
    nav = pd.read_csv(directory / "equity.csv", index_col=0, parse_dates=True)
    fills = [json.loads(line) for line in (directory / "fills.jsonl").read_text().splitlines() if line]
    symbol = config["codes"][0]
    frame = pd.read_csv(case["bridge"]["sources"][0]["path"], index_col=0, parse_dates=True)
    assert len(fills) == 2 and fills[0]["action"] == "open" and fills[1]["reason"] == "end_of_backtest"
    quantity = fills[0]["signed_quantity"]
    assert quantity > 0 and fills[0]["timestamp"][:10] < event["date"]
    assert fills[-1]["signed_quantity"] == -quantity
    assert quantity % config["hk_lot_sizes"][symbol] == 0
    cash_journal = {r["date"]: r for r in read(directory / "cash_account_journal.json")}
    dividend_marks = read(directory / "timed_dividend_journal.json")
    native_marks = {m["date"]: m for m in dividend_marks}
    claims = read(directory / "timed_dividend_claims.json")
    receivables = read(directory / "cash_receivables.json")
    assert len(claims) == 1 and claims[0]["quantity"] == quantity and claims[0]["settled"]
    cash, held, claim = float(config["initial_cash"]), 0., 0.
    rows, nav_errors, cash_errors = [], [], []
    for timestamp, equity in nav.iterrows():
        day = str(timestamp.date())
        expected = 0.
        phase, fxdate = "not_entitled", None
        if day >= event["date"]:
            if day > event["conversion_known_date"]:
                expected = event["final_hkd_amount"]
                phase = "final_conversion"
            else:
                mark = coverage[(coverage.currency == event["declared_currency"]) & (coverage.session == day)].iloc[0]
                rate = float(mark.hkd_per_unit)
                fxdate = mark.observation_date
                assert mark.known_date < day and (date.fromisoformat(day)-date.fromisoformat(fxdate)).days <= 14
                if case["kind"] == "future_FX_perturbation" and mark.known_date >= case["causal_cutoff"]:
                    rate *= 3
                expected = event["declared_amount"] * rate
                phase = "observed_fx_estimate"
            expected *= (1 - event["withholding_rate"]) * quantity
        cash += expected - claim
        claim = expected
        daily_fills = [f for f in fills if f["timestamp"][:10] == day]
        terminal = [f for f in daily_fills if f["reason"] == "end_of_backtest"]
        for fill in daily_fills:
            q, price, fee = fill["signed_quantity"], fill["execution_price"], fill["fee"]
            lot = config["hk_lot_sizes"][symbol]
            assert q % lot == 0 and abs(fill["notional"] - abs(q)*price) < 1e-7
            previous = frame.iloc[frame.index.get_loc(timestamp)-1]
            assert abs(q) <= previous.volume * .001 + 1e-8
            reference = float(frame.loc[timestamp, "open" if q > 0 else "close"])
            assert abs(price - reference*(1+config["slippage_hk"]*(1 if q > 0 else -1))) < 1e-10
            assert abs(fee - max(abs(q)*price*config["hk_all_in_fee_bps"]/10000, config["hk_minimum_fee"])) < 1e-8
            if q > 0:
                assert abs(q)*price+fee <= cash + 1e-7
            if fill in terminal:
                # Native terminal liquidation follows that day's cash journal.
                journal = cash_journal[day]
                cash_errors.append(abs(cash-journal["capital_including_claims"]))
            cash -= q*price + fee
            held += q
        locked_dividend = claim if day <= event["pay_date"] else 0.
        if not terminal:
            journal = cash_journal[day]
            cash_errors += [abs(cash-journal["capital_including_claims"]), abs(cash-locked_dividend-journal["available_cash"])]
            assert journal["available_cash"] >= -1e-7
        value = cash + held * float(frame.loc[timestamp, "close"])
        nav_errors.append(abs(value-equity.equity))
        if day in native_marks:
            actual = native_marks[day]
            assert actual["phase"] == phase and abs(actual["amount_hkd"]-claim) < 1e-8
            assert actual["released"] == (day > event["pay_date"])
            if fxdate:
                assert actual["fx_date"] == fxdate and actual["fx_known_date"] < day
        rows.append({"key": row["key"], "kind": case["kind"], "event_id": case["event_id"], "date": day,
            "actual_native_equity": equity.equity, "source_reconciled_equity": value, "dividend_mark_hkd": claim,
            "original_entitled_quantity": quantity, "current_held_quantity": held,
            "capital_including_claims": cash, "phase": phase, "tax_scenario": event["withholding_rate"]})
    assert held == 0 and max(nav_errors) < 1e-7 and max(cash_errors) < 1e-7
    dividend = receivables[claims[0]["receivable_index"]]
    assert dividend["date"] == event["pay_date"] and abs(dividend["amount"]-claim) < 1e-8
    final = [m for m in dividend_marks if m["phase"] == "final_conversion"]
    assert final and final[-1]["released"] and all(m["conversion_date"] is None for m in final)
    summary = {"key": row["key"], "kind": case["kind"], "event_id": case["event_id"], "nav_rows": len(nav), "actual_fills": len(fills),
        "quantity": quantity, "max_NAV_error": max(nav_errors), "max_cash_error": max(cash_errors),
        "first_final_usable_session": final[0]["date"], "release_session": final[-1]["date"],
        "net_paid_dividend_hkd": claim, "tax_scenario": event["withholding_rate"]}
    save(run / "source_cash_reconciliation.json", {"summary": summary, "daily_rows": rows,
        "not_a_separate_strategy_or_order_generator": True, "fills_owned_by_native_engine": True})
    save(run / "technical_scope.json", {"kind": case["kind"], "source_admission": case["kind"] == "real_source_engineering",
        "counterfactual_values": case["kind"] != "real_source_engineering",
        "source_URL_meaning": "baseline primary source; any explicitly named perturbation changes values solely for a causality test",
        "new_alpha_or_investment_performance_claim": False})
    return summary, rows


def main():
    protocol, results = read(HERE / "protocol.json"), read(HERE / "results.json")
    cases = {r["key"]: r for r in protocol["cases"]}
    accounts = results["accounts"]
    assert len(accounts) == len(cases) == 20
    db = sqlite3.connect(HERE / "runtime/accounts_v1/strategy_store.db")
    coverage = pd.read_csv(HERE / "fx_session_coverage.csv", dtype={"date": str, "session": str, "observation_date": str, "known_date": str})
    summaries, rows = [], []
    for row in accounts:
        assert row["status"] == "ok" and row["bench"]["status"] == "recorded" and row["bench_rows"] == row["detail_bench_rows"] == 1
        assert row["lifecycle_status"] == "disabled"
        assert db.execute("select status from artifacts where id=?",[row["artifact_id"]]).fetchone() == ("disabled",)
        assert db.execute("select artifact_id,bench_type,run_dir from bench_history where artifact_id=?",[row["artifact_id"]]).fetchall() == [(row["artifact_id"], "initial", row["run_dir"])]
        run = Path(row["run_dir"])
        assert read(run / "state.json")["status"] == "success"
        provenance = read(run / "research_provenance.json")
        for key, file in [("config_sha256",run/"config.json"),("signal_sha256",run/"code/signal_engine.py"),("bridge_sha256",run/"data_bridge.yaml")]:
            assert sha(file) == provenance[key]
        summary, detail = audit(row, cases[row["key"]], coverage)
        summaries.append(summary)
        rows.extend(detail)
    assert db.execute("select count(*) from bench_history").fetchone()[0] == 20
    db.close()
    causal = []
    by_key = {r["key"]:r for r in accounts}
    for case in cases.values():
        if "parent_key" not in case:
            continue
        a = Path(by_key[case["parent_key"]]["run_dir"]) / "artifacts"
        b = Path(by_key[case["key"]]["run_dir"]) / "artifacts"
        cutoff = pd.Timestamp(case["causal_cutoff"])
        av = pd.read_csv(a/"equity.csv",index_col=0,parse_dates=True)
        bv = pd.read_csv(b/"equity.csv",index_col=0,parse_dates=True)
        pd.testing.assert_frame_equal(av.loc[:cutoff],bv.loc[:cutoff],check_exact=True)
        assert not av.equals(bv)
        af,bf = [json.loads(x) for x in (a/"fills.jsonl").read_text().splitlines()], [json.loads(x) for x in (b/"fills.jsonl").read_text().splitlines()]
        assert [f for f in af if f["timestamp"][:10] <= case["causal_cutoff"]] == [f for f in bf if f["timestamp"][:10] <= case["causal_cutoff"]]
        causal.append({"case":case["key"],"actual_NAV_prefix_exact":True,"actual_fill_prefix_exact":True,"future_effect_verified":True})
    assert len(causal) == 2
    tax_checks = []
    real = [r for r in summaries if r["kind"] == "real_source_engineering"]
    for event_id in sorted({r["event_id"] for r in real}):
        group = sorted((r for r in real if r["event_id"] == event_id), key=lambda r: r["tax_scenario"])
        assert len(group) == 3 and [r["tax_scenario"] for r in group] == [0, .1, .2]
        assert len({r["quantity"] for r in group}) == 1
        baseline = group[0]["net_paid_dividend_hkd"]
        prefix = None
        for r in group:
            assert abs(r["net_paid_dividend_hkd"]-baseline*(1-r["tax_scenario"])) < 1e-8
            run = Path(by_key[r["key"]]["run_dir"])
            nav = pd.read_csv(run/"artifacts/equity.csv",index_col=0,parse_dates=True)
            before = nav[nav.index < pd.Timestamp(event_id.split(":")[1])]
            if prefix is not None:
                pd.testing.assert_frame_equal(prefix,before,check_exact=True)
            prefix = before
        tax_checks.append({"event_id":event_id,"before_ex_NAV_exact":True,"entitled_quantity_same":True,"paid_net_ratios":[1,.9,.8]})
    for path, digest in {**protocol["source_hashes"], **protocol["input_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(path) == digest, path
    pd.DataFrame(rows).to_csv(HERE / "native_source_cash_rows.csv", index=False)
    save(HERE / "validation.json", {"status":"PASS_REAL_SOURCE_ENGINEERING_ONLY", "actual_native_runs":20,"actual_SQLite_benches_read":20,
        "disabled_artifacts":20,"real_source_tax_sensitivities":18,"causal_perturbations":causal,
        "tax_sensitivity_reconciliations":tax_checks,
        "native_NAV_rows_reconciled":len(rows),"actual_fills_reconciled":sum(r["actual_fills"] for r in summaries),
        "max_NAV_error":max(r["max_NAV_error"] for r in summaries),"max_cash_error":max(r["max_cash_error"] for r in summaries),
        "summaries":summaries,"source_and_old_artifact_hashes_unchanged":True,
        "new_alpha_candidates":0,"corrected_whole_universe_returns_profit_win":"UNKNOWN","independent_strategy_validation":False})
    print("PASS: 20 actual native benches;",len(rows),"NAV rows; 40 actual fills; 2 causal perturbations")


if __name__ == "__main__":
    main()
