"""Complete original daily corpus -> native Registry flow -> monthly inputs."""

import csv
from decimal import Decimal
import math
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha
from backtest.loaders.finra_flow_inputs import flow_daily_panels, require_complete_flow_capture
from backtest.loaders.finra_short_volume import finra_available_at
from src.factors.registry import Registry


def panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision="round_trip")


def main():
    captured=require_complete_flow_capture(HERE)
    p=captured["protocol"]
    for file,digest in p["inputs"].items():
        assert sha(file)==digest,file
    out=HERE/"runtime/inputs"
    out.mkdir(exist_ok=False)
    price_dir=Path(p["feature_price_dir"])
    prices=panel(price_dir/"price.csv")
    nonordinary=panel(price_dir/"nonordinary.csv")
    inputs=flow_daily_panels(HERE,prices,nonordinary,contracts_path=out/"daily_source_contracts.csv")
    frames=inputs["panel"]
    for key,value in frames.items():
        value.to_csv(out/(key+".csv"))
    factor_id=p["factor_ids"][0]
    registry=Registry()
    daily=registry.compute(factor_id,frames)
    daily.to_csv(out/"native_daily_factor.csv")
    plan=captured["plan"]
    dates=pd.DatetimeIndex([row["decision"] for row in plan["decisions"]])
    raw=pd.DataFrame(np.nan,index=dates,columns=prices.columns)
    for row in plan["decisions"]:
        span=pd.DatetimeIndex(row["source_sessions"])
        end=span[-1];location=frames["close"].index.get_loc(end)
        assert len(span)==21 and span.equals(frames["close"].index[location-20:location+1])
        assert finra_available_at(str(end.date()))<pd.Timestamp(row["decision_at"])
        raw.loc[row["decision"]]=daily.loc[end]
    # Exact reported decimals independently reconcile every source window.
    source={}
    with (out/"daily_source_contracts.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            key=(row["trade_date"],row["quote_symbol"])
            assert key not in source
            source[key]=(row["short_raw"],row["total_raw"],row["continuity_admitted"]=="True")
    checks=0;unknown=0
    for row in plan["decisions"]:
        for code in raw.columns:
            values=[source.get((day,code)) for day in row["source_sessions"]]
            known=all(v is not None and v[2] and Decimal(v[1])>0 for v in values)
            known &= pd.notna(frames["close"].at[pd.Timestamp(row["source_sessions"][-1]),code])
            actual=raw.at[pd.Timestamp(row["decision"]),code]
            if known:
                expected=-sum(Decimal(v[0])/Decimal(v[1]) for v in values)/21
                assert math.isfinite(actual) and abs(actual-float(expected))<1e-12
            else:
                assert pd.isna(actual)
                unknown+=1
            checks+=len(values)
    raw.to_csv(out/"raw_monthly.csv")
    # Publication lags are tested independently of feature row labels.
    # Delete future volumes/quotes, and perturb future values at a middle clock.
    pivot=plan["decisions"][21]["source_sessions"][-1]
    prefix={key:frame.loc[:pivot] for key,frame in frames.items()}
    first=registry.compute(factor_id,prefix)
    pd.testing.assert_frame_equal(daily.loc[:pivot],first,check_exact=True)
    changed={key:frame.copy() for key,frame in frames.items()}
    changed["finra_short_volume"].loc[changed["close"].index>pd.Timestamp(pivot)]=0
    changed["finra_total_volume"].loc[changed["close"].index>pd.Timestamp(pivot)]*=17
    changed["close"].loc[changed["close"].index>pd.Timestamp(pivot)]*=13
    pd.testing.assert_frame_equal(daily.loc[:pivot],registry.compute(factor_id,changed).loc[:pivot],check_exact=True)
    save(out/"source_day_coverage.json",inputs["source_day_coverage"])
    save(out/"registry_metadata.json",{factor_id:registry.get(factor_id).meta})
    dependencies=dict(p["inputs"])
    dependencies.update(inputs["source_dependencies"])
    for file in [price_dir/"price.csv",price_dir/"nonordinary.csv",HERE/"protocol.json",HERE/"capture_plan.json",
        HERE/"registry_identifier_correction.json",HERE/"protocol_v0_long_identifier.json",
        HERE/"runtime/capture_process.json",HERE/"runtime/capture_terminal.json",HERE/"runtime/capture_results.json",
        ROOT/"agent/backtest/loaders/finra_short_volume.py",ROOT/"agent/backtest/loaders/finra_flow_inputs.py",
        ROOT/"agent/src/factors/zoo/core/neg_finra_short_ratio_21.py"]+list(HERE.glob("*.py"))+list(out.glob("*.csv")):
        dependencies[str(file)]=sha(file)
    save(out/"receipt.json",dict(status="complete",source_days=len(frames["close"]),monthly_decisions=len(dates),
        security_months=raw.size,scalar_daily_source_cell_checks=checks,unknown_security_months=unknown,
        source_rows_linked=len(source),source_schema_transition_preserved=True,
        exact_future_truncation_and_mutation=True,original_publication_lag_checked=42,
        identity_model=inputs["identity_model"],dependencies=dependencies,
        native_factor_analysis_calls=0,native_accounts=0,new_market_requests=0,new_dividend_requests=0,
        new_corporate_action_requests=0,goal_complete=False))
    print("FINRA_INPUTS_COMPLETE",len(frames["close"]),"source days",raw.size-unknown,"known security months",flush=True)


if __name__=="__main__":
    main()
