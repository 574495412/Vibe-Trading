"""Evaluate the fixed valuation blends against a same-pool native control."""
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.validation import paired_block_bootstrap

from common import HERE,read,save,sha
from freeze import SHARES, FINANCIAL
from verify import compare


def diagnostics(protocol,folder):
    checks = []
    for row in read(folder/"factor_receipts.json"):
        summary = row["result"]
        directory = Path(summary["output_dir"])
        ic = pd.read_csv(directory/"ic_series.csv").IC
        groups = pd.read_csv(directory/"group_equity.csv",index_col=0)
        assert sha(directory/"group_equity.csv")==row["group_sha256"]
        assert len(ic)==summary["ic_count"] and abs(ic.mean()-summary["ic_mean"])<5.1e-7
        assert np.allclose(groups.iloc[-1],list(row["group_final"].values()),atol=1e-12,rtol=0)
        gate = protocol["predictive"]
        passed = (summary["ic_mean"]>gate["ic_mean"] and summary["ir"]>gate["ir"]
                  and summary["ic_positive_ratio"]>gate["positive_ratio"] and len(ic)>=gate["min_observations"])
        checks.append(dict(row,passed=passed,ic_sha256=sha(directory/"ic_series.csv")))
    assert len(checks)==30
    return checks


def monthly(row,decisions):
    run = Path(row["run_dir"])
    nav = pd.read_csv(run/"artifacts/equity.csv",index_col=0,parse_dates=True,float_precision="round_trip").equity
    months = nav.resample("ME").last()
    assert len(months)==decisions and months.gt(0).all()
    returns = months.pct_change(fill_method=None)
    returns.iloc[0] = months.iloc[0]/read(run/"config.json")["initial_cash"]-1
    years = (nav.index[-1]-nav.index[0]).days/365.25
    assert abs(np.prod(1+returns)**(1/years)-1-row["calendar_cagr"])<1e-10
    return returns,years


def main():
    runtime = HERE/"runtime"
    prepared = runtime/"inputs_US_recent_v2"
    protocol = read(HERE/"protocol.json")
    assert sha(HERE/"protocol.json")==read(HERE/"freeze_receipt.json")["protocol_sha256"]
    official = read(SHARES/"input_manifest.json")
    input_hashes = read(prepared/"prepared.json")["source_and_input_hashes"]
    tied = {p:d for p,d in input_hashes.items() if Path(p).parent==FINANCIAL}
    assert tied and all(official["sources"][path]==digest==sha(path) for path,digest in tied.items())
    checks = diagnostics(protocol,prepared)
    verified = read(runtime/"us_recent_v1/verified.json")
    cases = {(r["policy"],r["cost"],r["claim"]):r for r in verified["accounts"]}
    assert len(cases)==12
    parity = {}
    series = {}
    for (policy,cost,claim),row in cases.items():
        if claim=="zero":
            parity[policy,cost] = not compare(row,cases[policy,cost,"gross"],("equity.csv",))["different"]
        series[policy,cost,claim]=monthly(row,protocol["cohorts"]["US_recent"]["decisions"])
    uncertainty, comparisons, results = [], [], {}
    settings = protocol["uncertainty"]
    family = settings["family_size"]
    for policy in ("ocfy_blend","fcfy_blend"):
        raw = "raw_"+policy.removesuffix("_blend")
        required = [x for x in checks if x["factor"] in (policy,raw) and x["horizon"]==protocol["predictive"]["primary_label"]
                    and x["split"] in ("all","replay")]
        assert len(required)==4
        for cost in protocol["costs"]:
            for claim in protocol["claim_scenarios"]:
                baseline = cases["baseline",cost,claim]
                candidate = cases[policy,cost,claim]
                left,right = (read(Path(r["run_dir"])/"config.json") for r in (baseline,candidate))
                assert {k:v for k,v in left.items() if k!="artifact_id"}=={k:v for k,v in right.items() if k!="artifact_id"}
                spread = candidate["calendar_cagr"]-baseline["calendar_cagr"]
                drawdown = candidate["max_drawdown"]-baseline["max_drawdown"]
                comparisons.append(dict(policy=policy,cost=cost,claim=claim,delta_cagr=spread,
                                        delta_drawdown=drawdown,passed=spread>0 and drawdown>=0))
                if claim=="gross" and parity["baseline",cost] and parity[policy,cost]:
                    continue
                x,years = series[policy,cost,claim]
                y,other_years = series["baseline",cost,claim]
                assert years==other_years and x.index.equals(y.index)
                for length in (settings["main_months"],*settings["sensitivity_months"]):
                    result=paired_block_bootstrap(x,y,block_length=length,n_bootstrap=settings["draws"],
                        annualization=len(x)/years,confidence=.95,seed=settings["seed"],family_sizes=(1,family))
                    assert abs(result["cagr_spread"]-spread)<1e-10
                    uncertainty.append(dict(policy=policy,cost=cost,claim=claim,primary=claim=="zero" and length==settings["main_months"],result=result))
        prediction=all(x["passed"] for x in required)
        economics=all(r["passed"] for r in comparisons if r["policy"]==policy)
        statistical=all(next(i["positive_lower_bound"] for i in r["result"]["intervals"] if i["family_size"]==family)
                        for r in uncertainty if r["policy"]==policy and r["primary"])
        results[policy]=dict(prediction=prediction,economic=economics,uncertainty=statistical,
                             passed=prediction and economics and statistical)
    pd.DataFrame({"/".join(key):value[0] for key,value in series.items()}).to_csv(HERE/"monthly_native_returns.csv")
    save(HERE/"results.json",dict(actual_benches=len(cases),accounts=verified["accounts"],factors=checks,
         input_review=read(prepared/"input_review.json"),annual_issuer_input_parity_count=len(tied),
         claim_nav_parity={"/".join(key):value for key,value in parity.items()},economic_comparisons=comparisons,
         uncertainty=uncertainty,gates=results,independent_oos=False,production_eligible=False,broader_goal_complete=False))
    print("EVALUATED",len(cases),len(tied),"issuer inputs",results)


if __name__=="__main__":
    main()
