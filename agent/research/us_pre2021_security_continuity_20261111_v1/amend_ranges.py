"""An explicit diagnostic field amendment; raw files and volume remain intact."""
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.base import validate_ohlc
from backtest.loaders.local_loader import DataLoader
from capture_sources import HERE,read,save,sha


def main():
    old=HERE.parent/"us_pre2021_universe_inputs_20261111_v1"
    seal=read(old/"completion.json")
    specs={"UA":("prices_v1",["2021-05-05"]),
           "HBI":("longbridge_v1",["2020-11-18","2021-05-05"]),
           "LEG":("longbridge_v1",["2020-11-18","2021-05-05"]),
           "LB":("longbridge_v1",["2021-05-05"])}
    out=HERE/"runtime/range_amendment_v1"
    out.mkdir(exist_ok=False)
    policy=dict(purpose="Isolate sourced high/low corrections without changing original entry/exit prices or capacity volumes.",
        account_outcomes_seen=False,fields_to_replace=["high","low"],fields_retained=["open","close","volume"],
        primary_new_cohort_input=False,source_volume_disagreements_retained=True,
        original_source_files_untouched=True,prior_source_comparison_sha256=sha(HERE/"initial_source_comparison.json"),
        previous_protocol_sha256=sha(HERE/"bar_reconciliation_protocol.json"))
    save(out/"policy.json",policy)
    changes,bridges=[],[]
    for symbol,(stage,dates) in specs.items():
        original=old/"runtime"/stage/(symbol+".csv")
        assert sha(original)==seal["sha256"][str(original.relative_to(old))]
        source=HERE/"runtime/sina_v2"/(symbol+".csv")
        a,b=(pd.read_csv(p,index_col=0,parse_dates=True,float_precision="round_trip") for p in (original,source))
        both=a.index.intersection(b.index)
        assert len(both)>=250
        assert abs(float((b.loc[both].close/a.loc[both].close).median())-1)<1e-7
        amended=a.copy()
        for day in dates:
            timestamp=pd.Timestamp(day)
            try:
                validate_ohlc(a.loc[[timestamp]],strategy="raise")
            except ValueError:
                pass
            else:
                raise AssertionError("Original flagged row unexpectedly valid")
            validate_ohlc(b.loc[[timestamp]],strategy="raise")
            np.testing.assert_allclose(a.loc[timestamp,["open","close"]],b.loc[timestamp,["open","close"]],rtol=0,atol=1e-6)
            amended.loc[timestamp,["high","low"]]=b.loc[timestamp,["high","low"]]
            changes.append(dict(symbol=symbol,date=day,fields=["high","low"],
                original=a.loc[timestamp].to_dict(),observed_alternate=b.loc[timestamp].to_dict(),
                amended=amended.loc[timestamp].to_dict(),original_path=str(original),original_sha256=sha(original),
                alternate_path=str(source),alternate_sha256=sha(source),
                alternate_volume_agrees=bool(a.at[timestamp,"volume"]==b.at[timestamp,"volume"])))
        pd.testing.assert_frame_equal(a[["open","close","volume"]],amended[["open","close","volume"]],check_exact=True)
        untouched=~a.index.isin(pd.to_datetime(dates))
        pd.testing.assert_frame_equal(a.loc[untouched],amended.loc[untouched],check_exact=True)
        validate_ohlc(amended,strategy="raise")
        output=out/(symbol+".csv")
        amended.to_csv(output,index_label="date")
        roundtrip=pd.read_csv(output,index_col=0,parse_dates=True,float_precision="round_trip")
        pd.testing.assert_frame_equal(roundtrip,amended,check_exact=True,check_names=False)
        bridges.append(dict(symbol=symbol+".US",type="csv",path=str(output),columns={}))
        assert sha(original)==seal["sha256"][str(original.relative_to(old))]
    bridge=out/"bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=bridges),sort_keys=False))
    frames=DataLoader(config_path=bridge).fetch([p["symbol"] for p in bridges],"2019-01-01","2022-12-31",interval="1D")
    assert len(frames)==4
    for row in bridges:
        expected=pd.read_csv(row["path"],index_col=0,parse_dates=True,float_precision="round_trip")
        actual=frames[row["symbol"]]
        assert len(actual)==len(expected) and actual.index.equals(expected.index)
        np.testing.assert_allclose(actual[["open","high","low","close","volume"]],expected[["open","high","low","close","volume"]],rtol=1e-14,atol=1e-12)
    save(HERE/"range_amendment_review.json",dict(changes=changes,amended_rows=len(changes),native_frames=4,
        native_ohlc_structural_check_passed=True,open_close_volume_exactly_preserved=True,
        original_sources_unchanged=True,primary_new_cohort_input=False,
        volume_disagreements=sum(not r["alternate_volume_agrees"] for r in changes),
        native_bridge_sha256=sha(bridge),new_accounts_run=0))
    print("RANGE_AMENDMENT",len(changes),"rows; original open/close/volume retained; native frames",len(frames),flush=True)


if __name__=="__main__":main()
