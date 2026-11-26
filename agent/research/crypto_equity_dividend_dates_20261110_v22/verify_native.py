"""Reconcile four actual native date checks, not a substitute return engine."""
import json
from pathlib import Path
import sqlite3

import pandas as pd

from common import HERE, read, save, sha


def audit(row, case):
    run = Path(row["run_dir"])
    config = read(run / "config.json")
    event = config["hk_corporate_actions"][0]
    symbol = event["symbol"]
    directory = run / "artifacts"
    frame = pd.read_csv(case["bridge"]["sources"][0]["path"], index_col=0, parse_dates=True)
    nav = pd.read_csv(directory / "equity.csv", index_col=0, parse_dates=True)
    fills = [json.loads(line) for line in (directory / "fills.jsonl").read_text().splitlines() if line]
    assert len(fills) == 2 and fills[0]["action"] == "open" and fills[1]["reason"] == "end_of_backtest"
    assert fills[0]["timestamp"][:10] == config["rebalance_mask"][0]
    quantity = fills[0]["signed_quantity"]
    assert quantity > 0 and fills[-1]["signed_quantity"] == -quantity
    assert quantity % config["hk_lot_sizes"][symbol] == 0
    processing = next(str(d.date()) for d in frame.index if str(d.date()) >= event["date"])
    expected_entitled = case["expected_entitlement"]
    if expected_entitled:
        assert fills[0]["timestamp"][:10] < processing
    else:
        assert fills[0]["timestamp"][:10] == processing
    claim_amount = quantity * event["declared_amount"] if expected_entitled else 0.0
    claims = read(directory / "timed_dividend_claims.json")
    journal = read(directory / "timed_dividend_journal.json")
    actions = read(directory / "corporate_action_journal.json")
    if expected_entitled:
        assert len(claims) == 1 and claims[0]["quantity"] == quantity and claims[0]["settled"]
        assert len(actions) == 1 and actions[0]["date"] == event["date"] and actions[0]["processed_session"] == processing
        assert journal[0]["date"] == processing
        assert all(m["phase"] == "declared_hkd" and abs(m["amount_hkd"]-claim_amount) < 1e-8 for m in journal)
        assert all(m["released"] == (m["date"] > event["pay_date"]) for m in journal)
        receivable = read(directory / "cash_receivables.json")[claims[0]["receivable_index"]]
        assert receivable["date"] == event["pay_date"] and abs(receivable["amount"]-claim_amount) < 1e-8
    else:
        assert not claims and not journal and not actions
    cash_journal = {r["date"]: r for r in read(directory / "cash_account_journal.json")}
    cash, held, recognized = float(config["initial_cash"]), 0.0, 0.0
    nav_errors, cash_errors, daily = [], [], []
    for stamp, actual in nav.iterrows():
        day = str(stamp.date())
        expected_claim = claim_amount if day >= processing else 0.0
        cash += expected_claim - recognized
        recognized = expected_claim
        day_fills = [f for f in fills if f["timestamp"][:10] == day]
        terminal = any(f["reason"] == "end_of_backtest" for f in day_fills)
        for fill in day_fills:
            q, price, fee = fill["signed_quantity"], fill["execution_price"], fill["fee"]
            assert q % config["hk_lot_sizes"][symbol] == 0
            previous = frame.iloc[frame.index.get_loc(stamp)-1]
            assert abs(q) <= previous.volume * .001 + 1e-8
            reference = float(frame.loc[stamp, "open" if q > 0 else "close"])
            assert abs(price-reference*(1+config["slippage_hk"]*(1 if q > 0 else -1))) < 1e-10
            assert abs(fee-max(abs(q)*price*config["hk_all_in_fee_bps"]/10000,config["hk_minimum_fee"])) < 1e-8
            assert abs(fill["notional"]-abs(q)*price) < 1e-7
            if q > 0:
                assert abs(q)*price+fee <= cash+1e-7
            if fill["reason"] == "end_of_backtest":
                cash_errors.append(abs(cash-cash_journal[day]["capital_including_claims"]))
            cash -= q*price+fee
            held += q
        locked = expected_claim if day <= event["pay_date"] else 0.0
        if not terminal:
            cash_errors += [abs(cash-cash_journal[day]["capital_including_claims"]),abs(cash-locked-cash_journal[day]["available_cash"])]
        expected_nav = cash+held*float(frame.loc[stamp,"close"])
        nav_errors.append(abs(expected_nav-actual.equity))
        daily.append({"key":row["key"],"date":day,"native_equity":actual.equity,"fill_and_source_reconciled_equity":expected_nav,
                      "entitled_quantity":quantity if expected_entitled else 0,"marked_dividend_hkd":expected_claim,
                      "locked_dividend_hkd":locked,"actual_fill_count":len(day_fills)})
    assert held == 0 and max(nav_errors) < 1e-7 and max(cash_errors) < 1e-7
    summary = {"key":row["key"],"native_NAV_rows":len(nav),"actual_fills":len(fills),"quantity":quantity,
               "expected_entitlement":expected_entitled,"contractual_event_date":event["date"],"actual_first_processing_session":processing,
               "gross_dividend_hkd":claim_amount,"max_NAV_error":max(nav_errors),"max_cash_error":max(cash_errors)}
    save(run/"source_cash_reconciliation.json",{"summary":summary,"daily_rows":daily,"native_engine_owns_all_fills_and_cash":True,"not_a_separate_strategy_account":True})
    return summary,daily


def main():
    protocol,results=read(HERE/"protocol.json"),read(HERE/"results.json")
    cases={c["key"]:c for c in protocol["cases"]}
    accounts=results["accounts"]
    assert len(cases)==len(accounts)==4
    db=sqlite3.connect(HERE/"runtime/accounts_v1/strategy_store.db")
    summaries,daily=[],[]
    for row in accounts:
        assert row["status"]=="ok" and row["bench"]["status"]=="recorded"
        assert row["bench_rows"]==row["detail_bench_rows"]==1 and row["lifecycle_status"]=="disabled"
        assert db.execute("select status from artifacts where id=?",[row["artifact_id"]]).fetchone()==("disabled",)
        assert db.execute("select artifact_id,bench_type,run_dir from bench_history where artifact_id=?",[row["artifact_id"]]).fetchall()==[(row["artifact_id"],"initial",row["run_dir"])]
        run=Path(row["run_dir"])
        assert read(run/"state.json")["status"]=="success"
        provenance=read(run/"research_provenance.json")
        for field,path in [("config_sha256",run/"config.json"),("signal_sha256",run/"code/signal_engine.py"),("bridge_sha256",run/"data_bridge.yaml")]:
            assert sha(path)==provenance[field]
        summary,rows=audit(row,cases[row["key"]]);summaries.append(summary);daily+=rows
    assert db.execute("select count(*) from bench_history").fetchone()[0]==4
    db.close()
    runs={r["key"]:Path(r["run_dir"])/"artifacts" for r in accounts}
    a,b=runs["CM_contractual_non_session_ex"],runs["CM_processing_session_control"]
    same_files=["equity.csv","fills.jsonl","trades.csv","positions.csv","cash_account_journal.json"]
    parity={name:sha(a/name)==sha(b/name) for name in same_files}
    assert all(parity.values()),parity
    # The control intentionally appends a source annotation. All journal fields
    # other than that provenance string must remain exactly equal.
    ja,jb=read(a/"timed_dividend_journal.json"),read(b/"timed_dividend_journal.json")
    assert ja and len(ja)==len(jb)
    for left,right in zip(ja,jb):
        assert right["valuation_source"].startswith(left["valuation_source"]+"; Explicit diagnostic control:")
        assert {k:v for k,v in left.items() if k!="valuation_source"}=={k:v for k,v in right.items() if k!="valuation_source"}
    original,control=read(a/"corporate_action_journal.json"),read(b/"corporate_action_journal.json")
    assert original[0]["date"]=="2023-09-01" and control[0]["date"]=="2023-09-04"
    assert original[0]["processed_session"]==control[0]["processed_session"]=="2023-09-04"
    for path,digest in {**protocol["source_hashes"],**protocol["input_hashes"],**protocol["protected_hashes"]}.items():
        assert sha(path)==digest,path
    pd.DataFrame(daily).to_csv(HERE/"native_source_cash_rows.csv",index=False)
    save(HERE/"validation.json",{"status":"PASS_SOURCE_DATE_ENGINEERING_ONLY","actual_native_runs":4,"actual_SQLite_benches_read":4,"disabled_artifacts":4,
         "source_contracts":176,"remaining_source_contracts":0,"combined_per_share_marks_equal":read(HERE/"combined_native_per_share_reconciliation.json")["actual_mark_rows_compared"],
         "contractual_vs_processing_session_financial_parity":parity,"buy_on_first_ex_session_receives_no_old_dividend":True,
         "timed_journal_all_fields_equal_except_explicit_control_source_annotation":True,
         "native_NAV_rows_reconciled":len(daily),"actual_fills_reconciled":sum(s["actual_fills"] for s in summaries),"summaries":summaries,
         "max_NAV_error":max(s["max_NAV_error"] for s in summaries),"max_cash_error":max(s["max_cash_error"] for s in summaries),
         "new_investment_candidates":0,"corrected_US_HK_returns_profit_campaign_win":"UNKNOWN","independent_strategy_validation":False,
         "whole_universe_strategy_admission":"NOT_ADMITTED_PENDING_CAUSAL_FEATURE_REPAIR_AND_NATIVE_STRATEGY_RUNS","old_inputs_and_native_owner_unchanged":True})
    print({"actual_native_runs":4,"SQLite_benches":4,"NAV_rows":len(daily),"fills":sum(s["actual_fills"] for s in summaries),"processing_parity":True,"no_false_entitlement":True})


if __name__=="__main__":
    main()
