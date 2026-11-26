"""Evaluate the matched HK pilot accounts, factor artifacts and paired uncertainty."""
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.validation import paired_block_bootstrap

from common import HERE,read,save,sha

DATA=HERE.parent/"hk_cashflow_inputs_native_20261111_v1"


def monthly(row,count):
    run=Path(row["run_dir"])
    nav=pd.read_csv(run/"artifacts/equity.csv",index_col=0,parse_dates=True,float_precision="round_trip").equity
    ends=nav.resample("ME").last()
    assert len(ends)==count and ends.gt(0).all()
    gains=ends.pct_change(fill_method=None)
    gains.iloc[0]=ends.iloc[0]/read(run/"config.json")["initial_cash"]-1
    years=(nav.index[-1]-nav.index[0]).days/365.25
    assert abs(np.prod(1+gains)**(1/years)-1-row["calendar_cagr"])<1e-10
    return gains,years


def audit_factors(protocol):
    path=DATA/"factor_protocol.json"
    assert sha(path)==protocol["factor_protocol_sha256"]
    rules=read(path)
    gate=rules["predictive"]
    checks=[]
    for row in read(DATA/"runtime/factors_v1/factor_receipts.json"):
        summary=row["result"]
        folder=Path(summary["output_dir"])
        ic=pd.read_csv(folder/"ic_series.csv").IC
        groups=pd.read_csv(folder/"group_equity.csv",index_col=0)
        assert summary["status"]=="ok"
        assert sha(folder/"group_equity.csv")==row["group_sha256"]
        assert len(ic)==summary["ic_count"] and abs(ic.mean()-summary["ic_mean"])<5.1e-7
        assert np.allclose(groups.iloc[-1],list(row["group_final"].values()),atol=1e-12,rtol=0)
        threshold=(summary["ic_mean"]>gate["ic_mean"] and summary["ir"]>gate["ir"]
                   and summary["ic_positive_ratio"]>gate["positive_ratio"] and len(ic)>=gate["min_observations"])
        necessary=row["horizon"]==rules["primary"] and row["factor"] in ("raw_ocfy","ocfy_blend") and row["split"] in ("all","replay")
        checks.append(dict(row,threshold_pass=threshold,required=necessary,ic_sha256=sha(folder/"ic_series.csv")))
    assert len(checks)==18 and sum(row["required"] for row in checks)==4
    return checks


def main():
    protocol=read(HERE/"protocol.json")
    accounts=[]
    for batch in ("hk_v1","hk_remaining_v1"):
        evidence=read(HERE/"runtime"/batch/"verified.json")
        assert not evidence["failures"]
        accounts.extend(evidence["accounts"])
    cases={(a["policy"],a["cost"],a["claim"]):a for a in accounts}
    assert len(cases)==len(accounts)==8
    factors=audit_factors(protocol)
    settings=protocol["uncertainty"]
    comparisons, stats, paths=[],[],{}
    for cost in protocol["costs"]:
        for claim in protocol["claim_scenarios"]:
            a,b=(cases[p,cost,claim] for p in ("baseline","ocfy_blend"))
            left,right=(read(Path(r["run_dir"])/"config.json") for r in (a,b))
            assert {k:v for k,v in left.items() if k!="artifact_id"}=={k:v for k,v in right.items() if k!="artifact_id"}
            spread=b["calendar_cagr"]-a["calendar_cagr"]
            dd=b["max_drawdown"]-a["max_drawdown"]
            comparisons.append(dict(cost=cost,claim=claim,delta_cagr=spread,delta_max_drawdown=dd,
                economic_pass=spread>0 and dd>=0))
            x,years=monthly(b,69)
            y,other=monthly(a,69)
            assert years==other and x.index.equals(y.index)
            paths[f"baseline_{cost}_{claim}"]=y
            paths[f"ocfy_blend_{cost}_{claim}"]=x
            if claim==settings["primary_claim"]:
                item=paired_block_bootstrap(x,y,block_length=settings["block_length"],n_bootstrap=settings["draws"],
                    annualization=len(x)/years,confidence=.95,seed=settings["seed"],family_sizes=(1,settings["family_size"]))
                assert abs(item["cagr_spread"]-spread)<1e-10
                stats.append(dict(cost=cost,claim=claim,result=item))
    pd.DataFrame(paths).to_csv(HERE/"monthly_native_returns.csv")
    prediction=all(r["threshold_pass"] for r in factors if r["required"])
    economics=all(r["economic_pass"] for r in comparisons)
    uncertainty=all(r["result"]["intervals"][-1]["positive_lower_bound"] for r in stats)
    save(HERE/"results.json",dict(actual_benches=8,accounts=accounts,comparisons=comparisons,factors=factors,
         uncertainty=stats,gates=dict(prediction=prediction,economic=economics,uncertainty=uncertainty,
         passed=prediction and economics and uncertainty),broader_goal_complete=False))
    print("EVALUATED_HK",prediction,economics,uncertainty,flush=True)


if __name__=="__main__":
    main()
