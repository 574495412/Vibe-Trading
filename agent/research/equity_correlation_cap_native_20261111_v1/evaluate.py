"""Compare actual native account paths under the frozen correlation rule."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from backtest.validation import paired_block_bootstrap

from common import HERE, read, save, sha
from freeze import PRIOR
from verify import compare

FILES = ("equity.csv","fills.jsonl","trades.csv","positions.csv","cash_account_journal.json",
         "corporate_action_journal.json","target_positions.csv")


def verified_prior_controls(protocol):
    seal = read(protocol["inputs"]["prior_seal"]["path"])
    old = read(protocol["inputs"]["prior_results"]["path"])
    assert seal["stage_complete"] and old["actual_benches"]==36
    assert sha(PRIOR/"results.json")==seal["sha256"]["results.json"]
    accounts = {}
    databases = {}
    for row in old["accounts"]:
        if row["policy"]!="baseline":
            continue
        run = Path(row["run_dir"])
        db = run.parent.parent/"strategy_store.db"
        files = [db, run/"config.json", run/"state.json", run/"research_provenance.json",
                 run/"backtest_tool_receipt.json", *[run/"artifacts"/f for f in FILES]]
        for file in files:
            rel = str(file.relative_to(PRIOR))
            if rel in seal["sha256"]:
                assert sha(file)==seal["sha256"][rel], file
        assert read(run/"state.json")["status"]=="success"
        assert read(run/"backtest_tool_receipt.json")["bench_record"]["status"]=="recorded"
        if db not in databases:
            with sqlite3.connect(db.as_uri()+"?mode=ro&immutable=1",uri=True) as con:
                databases[db] = dict(con.execute("select artifact_id,run_dir from bench_history"))
            con.close()
        assert databases[db][row["artifact_id"]]==str(run)
        metadata = read(run/"research_provenance.json")
        item = read(HERE/"runtime"/f"inputs_{row['cohort']}_v1"/"prepared.json")["markets"][row["market"]]
        assert metadata["score_sha256"]==item["scores"]["baseline"]["sha256"]==sha(run/"code/score_panel.csv")
        assert metadata["bridge_sha256"]==item["bridge_sha256"]==sha(run/"data_bridge.yaml")
        accounts[row["cohort"],row["cost"],row["claim"]] = row
    assert len(accounts)==12
    return accounts


def same_account_inputs(control, candidate):
    paths = [Path(row["run_dir"]) for row in (control,candidate)]
    base, new = [read(path/"config.json") for path in paths]
    skip = {"artifact_id","us_corporate_actions"}
    assert {k:v for k,v in base.items() if k not in skip}=={k:v for k,v in new.items() if k not in skip}
    changed = []
    old_positions = None
    for original,revised in zip(base.get("us_corporate_actions",[]),new.get("us_corporate_actions",[]),strict=True):
        if original==revised:
            continue
        assert original["kind"]=="unsupported" and revised["kind"] in ("dividend","split")
        symbol,date = original["symbol"],original["date"]
        assert (symbol,date)==(revised["symbol"],revised["date"])
        if old_positions is None:
            old_positions = pd.read_csv(paths[0]/"artifacts/positions.csv",index_col=0,parse_dates=True)
        observed = old_positions.loc[old_positions.index<pd.Timestamp(date),symbol].iloc[-1]
        assert observed==0, (symbol,date,observed)
        changed.append(dict(symbol=symbol,date=date,prior_shares_or_weight=0.,kind=revised["kind"]))
    return changed


def monthly(row, expected):
    path = Path(row["run_dir"])
    data = pd.read_csv(path/"artifacts/equity.csv",index_col=0,parse_dates=True,float_precision="round_trip").equity
    month = data.resample("ME").last()
    assert len(month)==expected and month.gt(0).all()
    returns = month.pct_change(fill_method=None)
    returns.iloc[0] = month.iloc[0]/read(path/"config.json")["initial_cash"]-1
    years = (data.index[-1]-data.index[0]).days/365.25
    assert abs(np.prod(1+returns)**(1/years)-1-row["calendar_cagr"])<1e-10
    return returns,years


def funded_risk(row, matrix, top_k):
    path = Path(row["run_dir"])
    dates = pd.DatetimeIndex(matrix["executions"])
    positions = pd.read_csv(path/"artifacts/positions.csv",index_col=0,parse_dates=True).loc[dates]
    symbols = {s:i for i,s in enumerate(matrix["symbols"])}
    observations = []
    for day, blocked, available in zip(dates,matrix["blocked"],matrix["available"],strict=True):
        positive = positions.loc[day]
        held = sorted(positive.index[positive.gt(1e-12)])
        known = [symbols[s] for s in held if s in symbols and available[symbols[s]]]
        high = sum(bool(blocked[a,b]) for a,b in combinations(known,2))
        unknown = len(held)*(len(held)-1)//2 - len(known)*(len(known)-1)//2
        observations.append(dict(execution=str(day.date()),funded=len(held),known_conflicting_pairs=high,
                                 unknown_pairs=unknown))
    summary = dict(observations=observations, conflict_sessions=sum(r["known_conflicting_pairs"]>0 for r in observations),
                   total_known_conflicting_pairs=sum(r["known_conflicting_pairs"] for r in observations),
                   unknown_pair_sessions=sum(r["unknown_pairs"]>0 for r in observations))
    if row["policy"]=="correlation_cap":
        audit = read(path/"independent_selection_audit.json")
        assert [r["execution"] for r in audit]==[r["execution"] for r in observations]
        summary["incumbents_excluded_from_feasible_set"] = sum(len(r["forced_correlation"]) for r in audit)
        summary["unfilled_target_slots"] = sum(top_k-r["target_slots"] for r in audit)
    return summary


def main():
    parser = ArgumentParser()
    parser.add_argument("batches", nargs="+")
    args = parser.parse_args()
    protocol = read(HERE/"protocol.json")
    assert sha(HERE/"protocol.json")==read(HERE/"freeze_receipt.json")["protocol_sha256"]
    old = verified_prior_controls(protocol)
    verified = [read(HERE/"runtime"/b/"verified.json") for b in args.batches]
    rows = [r for b in verified for r in b["accounts"]]
    failures = [r for b in verified for r in b["failures"]]
    candidate = {(r["cohort"],r["cost"],r["claim"]):r for r in rows if r["policy"]=="correlation_cap"}
    baselines = [r for r in rows if r["policy"]=="baseline"]
    assert len(rows)==len(candidate)+len(baselines)
    parity, economics, uncertainty, gates, risk_records = [], [], [], {}, {}
    for baseline in baselines:
        key = baseline["cohort"],baseline["cost"],baseline["claim"]
        control = old[key]
        check = compare(control,baseline)
        assert not check["different"],check
        parity.append(dict(cohort=key[0], **check))
    assert len(parity)==3
    params = protocol["uncertainty"]
    family = params["family_size"]
    for cohort,rules in protocol["cohorts"].items():
        # Account positions after all fills can retain risk pairs during partial execution.
        item = read(HERE/"runtime"/f"inputs_{cohort}_v1"/"prepared.json")["markets"][rules["market"]]
        assert sha(item["pair_matrix"]["path"])==item["pair_matrix"]["sha256"]
        with np.load(item["pair_matrix"]["path"],allow_pickle=False) as cache:
            matrix = {name:cache[name] for name in cache.files}
        claims_match = {}
        monthly_paths = {}
        for cost in protocol["costs"]:
            keys = [(cohort,cost,claim) for claim in ("gross","zero")]
            old_parity = not compare(old[keys[0]],old[keys[1]],("equity.csv",))["different"]
            new_parity = (not compare(candidate[keys[0]],candidate[keys[1]],("equity.csv",))["different"]
                          if all(k in candidate for k in keys) else None)
            claims_match[cost] = dict(control=old_parity,candidate=new_parity)
            for claim in protocol["claim_scenarios"]:
                key = (cohort,cost,claim)
                if key not in candidate:
                    continue
                base,new = old[key],candidate[key]
                amendment_check = same_account_inputs(base,new)
                a,b = (funded_risk(row,matrix,rules["top_k"]) for row in (base,new))
                risk_records[new["key"]] = dict(baseline=a,candidate=b)
                spread = new["calendar_cagr"]-base["calendar_cagr"]
                dd = new["max_drawdown"]-base["max_drawdown"]
                effect = b["conflict_sessions"] < a["conflict_sessions"]
                economics.append(dict(cohort=cohort,cost=cost,claim=claim,delta_cagr=spread,
                  delta_max_drawdown=dd,delta_gross_exposure=new["average_gross_exposure"]-base["average_gross_exposure"],
                  high_correlation_sessions=[a["conflict_sessions"],b["conflict_sessions"]],effect=effect,
                  gate=spread>0 and dd>=0 and effect, cash_comparability=amendment_check))
                if claim!="zero" and old_parity and new_parity:
                    continue
                x,years = monthly(new,rules["decisions"])
                y,old_years = monthly(base,rules["decisions"])
                assert years==old_years and x.index.equals(y.index)
                monthly_paths[f"candidate_{cost}_{claim}"] = x
                monthly_paths[f"baseline_{cost}_{claim}"] = y
                for block in (params["main_months"],*params["sensitivity_months"]):
                    result = paired_block_bootstrap(x,y,block_length=block,n_bootstrap=params["draws"],
                        annualization=len(x)/years,confidence=.95,seed=params["seed"],family_sizes=(1,family))
                    assert abs(result["cagr_spread"]-spread)<1e-10
                    uncertainty.append(dict(cohort=cohort,cost=cost,claim=claim,primary=claim=="zero" and block==params["main_months"],
                                            result=result))
        if monthly_paths:
            pd.DataFrame(monthly_paths).to_csv(HERE/f"{cohort}_monthly_native_returns.csv")
        expected = {k for k in old if k[0]==cohort}
        subset = [r for r in economics if r["cohort"]==cohort]
        primary = [next(i["positive_lower_bound"] for i in r["result"]["intervals"] if i["family_size"]==family)
                   for r in uncertainty if r["cohort"]==cohort and r["primary"]]
        passed_economics = all(r["gate"] for r in subset) if len(subset)==4 else None
        passed_uncertainty = all(primary) if len(primary)==2 else None
        gates[cohort] = dict(economic=passed_economics,uncertainty=passed_uncertainty,
                            passed=passed_economics is True and passed_uncertainty is True,
                            missing_accounts=sorted(expected-candidate.keys()),claim_nav_parity=claims_match)
    save(HERE/"results.json",dict(batches=args.batches,new_native_benches=len(rows),candidate_benches=len(candidate),
        prior_control_benches=len(old),fresh_control_benches=len(baselines),accounts=rows,failures=failures,
        reused_controls=list(old.values()),control_parity=parity,funded_risk=risk_records,
        comparisons=economics,uncertainty=uncertainty,gates=gates,independent_oos=False,broader_goal_complete=False))
    print("EVALUATED",len(rows),"new benches,",len(candidate),"candidates")
    print(gates)


if __name__=="__main__":
    main()
