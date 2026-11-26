"""Build a causal HK cash-flow panel and run native factor diagnostics."""
from collections import Counter
from decimal import Decimal
import importlib.util
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from src.factors.registry import Registry
from src.quantlib.combination import combine_factors

from common import HERE,read,save,sha
from freeze import EXPANDED

old=HERE.parent/"equity_relative_volume_native_20261111_v1/prepare.py"
spec=importlib.util.spec_from_file_location("native_factor_diagnostic_helpers",old)
helpers=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


def frame(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision="round_trip")


def sources(protocol):
    files={key:Path(r["path"]) for key,r in protocol["sources"].items()}
    for key,path in files.items():
        assert sha(path)==protocol["sources"][key]["sha256"]
    return files


def annual_panel(protocol,annual,closes,events,quotes,dates,calendar):
    cash=pd.DataFrame(np.nan,index=dates,columns=closes.columns)
    value=cash.copy()
    review=[]
    counters=Counter()
    history={symbol:sorted((r for r in annual if r["symbol"]==symbol and r["status"]=="admitted_issuer_year"),
                           key=lambda r:r["fiscal_year"]) for symbol in closes}
    for d in dates:
        day=str(d.date())
        clock=calendar.session_close(d)+pd.Timedelta(minutes=5)
        for symbol in closes:
            candidates=[r for r in history[symbol] if pd.Timestamp(r["available_at"])<=clock]
            if not candidates:
                counters["no_filed_annual"]+=1
                continue
            record=candidates[-1]
            observed=pd.Timestamp(f"{record['fiscal_year']}-12-31")
            if (d-observed).days>protocol["fiscal_age_limit_days"]:
                counters["stale_annual"]+=1
                continue
            if any(observed<pd.Timestamp(e["date"])<=d for e in events.get(symbol,[])):
                counters["share_unit_or_identity_action_crossed"]+=1
                continue
            source=quotes[symbol]
            if d not in source.index or source.at[d,"volume"]<=0 or not np.isfinite(source.at[d,"close"]):
                counters["no_executable_nominal_quote"]+=1
                continue
            rate=Decimal(1)
            detail=None
            currency=record["cashflow"]["currency"]
            if currency!="HKD":
                rates=[r for r in quotes["FX"] if r["currency"]==currency and r["known_date"]<day
                       and 0<=(d-pd.Timestamp(r["date"])).days<=protocol["max_fx_age_days"]]
                if not rates:
                    counters["no_timely_hkd_fx"]+=1
                    continue
                detail=max(rates,key=lambda r:r["date"])
                assert sha(detail["source_path"])==detail["source_sha256"]
                rate=Decimal(detail["hkd_per_unit_decimal"])
                # USD source HKD/USD is already direct; CNY uses the archived cross.
                expect=Decimal(detail["raw_hkd_per_usd"])
                if currency=="CNY":
                    expect/=Decimal(detail["raw_cny_per_usd"])
                assert rate==expect
            v=Decimal(str(source.at[d,"close"]))*Decimal(record["ordinary_shares"]["issued_ordinary_shares"])
            numerator=Decimal(record["cashflow"]["cfo"])*rate
            assert v>0 and rate>0
            cash.at[d,symbol]=float(numerator)
            value.at[d,symbol]=float(v)
            review.append(dict(symbol=symbol,decision=day,fiscal_year=record["fiscal_year"],
                               disclosed_at=record["available_at"],currency=currency,
                               fx_observation=detail["date"] if detail else None,
                               operating_cashflow_hkd=str(numerator),market_equity_proxy_hkd=str(v)))
    return cash,value,review,dict(counters)


def labels(closes, dates, end_dates, events):
    result=pd.DataFrame(np.nan,index=dates,columns=closes.columns)
    for start,end in zip(dates,end_dates,strict=True):
        window=closes.loc[start:end]
        value=(window.iloc[-1]/window.iloc[0]-1).where(window.gt(0).all()&window.notna().all())
        for symbol,rows in events.items():
            if any(start<pd.Timestamp(r["date"])<=end for r in rows):
                value.at[symbol]=np.nan
        result.loc[start]=value
    return result


def main():
    protocol=read(HERE/"factor_protocol.json")
    paths=sources(protocol)
    expanded=read(paths["price_prepared"])
    folder=EXPANDED/"inputs_v3"
    statement=read(paths["admitted_annual"])
    symbols=read(HERE/"protocol.json")["intake_symbols"]
    used_files=[folder/"total_return.csv",folder/"events.json",*[folder/f"{symbol}.csv" for symbol in symbols]]
    for path in used_files:
        assert sha(path)==expanded["input_hashes"][str(path)]
    closes=frame(folder/"total_return.csv")[symbols]
    raw={symbol:frame(folder/f"{symbol}.csv") for symbol in symbols}
    events={symbol:[] for symbol in symbols}
    for event in read(folder/"events.json"):
        if event["symbol"] in events and event["kind"]!="dividend":
            events[event["symbol"]].append(event)
    item=read(paths["hk_fx_prepared"])["markets"]["HK"]
    assert sha(item["base_config"])==item["base_config_sha256"]
    raw["FX"]=read(item["base_config"])["hk_dividend_fx_observations"]
    dates=pd.DatetimeIndex(read(paths["calendar"])["markets"]["HK"]["calendars"]["monthly"]["decisions"])
    assert dates[0]==pd.Timestamp(protocol["sample"][0]) and dates[-1]==pd.Timestamp(protocol["sample"][1])
    assert dates.isin(closes.index).all()
    calendar=xcals.get_calendar("XHKG",start=dates[0],end=closes.index[-1])
    cash,value,review,exclusions=annual_panel(protocol,statement["rows"],closes,events,raw,dates,calendar)
    # April 2023 independent annual statement and December share documents agree
    # with the earlier point-in-time pilot when the same source units were used.
    pilot=read(paths["pilot"])["rows"]
    for r in pilot:
        matches=[x for x in review if x["symbol"]==r["symbol"] and x["decision"]==r["formation"]]
        if matches:
            assert Decimal(matches[0]["market_equity_proxy_hkd"])==Decimal(r["hkd_market_equity_proxy"])
            assert Decimal(matches[0]["operating_cashflow_hkd"])==Decimal(r["ocf_hkd"])
    registry=Registry()
    assert registry.health()["failed"]==0
    ids=protocol["factors"]
    ratio=registry.compute(ids["operating_cash_yield"],{"fund:annual_operating_cash_flow":cash,
                                                        "fund:reported_market_value":value})
    np.testing.assert_allclose(ratio,cash/value,equal_nan=True)
    close_inputs={"close":closes,"cash_dividend":closes*0,"split_ratio":closes*0+1}
    momentum=registry.compute(ids["momentum"],close_inputs).reindex(dates)
    risk=registry.compute(ids["low_volatility"],{"close":closes}).reindex(dates)
    common=ratio.notna()&momentum.notna()&risk.notna()
    eligible=common.sum(axis=1)>=protocol["min_names"]
    main_ends=pd.DatetimeIndex([*dates[1:],closes.index[-1]])
    assert (main_ends>dates).all()
    ranks={"momentum":momentum.where(common).rank(axis=1,pct=True),
           "risk":risk.where(common).rank(axis=1,pct=True)}
    base=combine_factors(ranks,method="equal",standardize=False).composite.where(common)
    ocf=ratio.where(common)
    blend=combine_factors({"base":base,"value":ocf.rank(axis=1,pct=True)},method="explicit",
                          weights={"base":.75,"value":.25},standardize=False).composite.where(common)
    scores={"baseline":base,"raw_ocfy":ocf,"ocfy_blend":blend}
    # Prefix test independently moves the values of later published annuals.
    pivot=pd.Timestamp(protocol["replay_split"])
    changed=[dict(row,cashflow=dict(row["cashflow"],cfo=str(Decimal(row["cashflow"]["cfo"])*10)))
             if row["status"]=="admitted_issuer_year" and pd.Timestamp(row["available_at"]).date()>=pivot.date()
             else row for row in statement["rows"]]
    c2,v2,_,_=annual_panel(protocol,changed,closes,events,raw,dates[dates<pivot],calendar)
    pd.testing.assert_frame_equal(cash.loc[dates<pivot],c2)
    pd.testing.assert_frame_equal(value.loc[dates<pivot],v2)
    stage=HERE/"runtime/factors_v1"
    stage.mkdir()
    end=closes.index.get_indexer(dates)
    quarter=[]
    before=-999
    for idx in end:
        if idx>=before+63 and idx+63<len(closes.index):
            quarter.append(idx)
            before=idx
    qdates=closes.index[quarter]
    qends=closes.index[np.asarray(quarter)+63]
    captures=[]
    for name,d,endpoints in (("next_month_end",dates,main_ends),("63_sessions_nonoverlap",qdates,qends)):
        keep=eligible.reindex(d).to_numpy()
        dates_used=d[keep]
        horizon={name:(labels(closes,dates_used,endpoints[keep],events).where(common.reindex(dates_used)),endpoints[keep])}
        captures.extend(helpers.run_factor_analysis(stage,{key:x.reindex(dates_used) for key,x in scores.items()},
                            horizon,dates_used,pivot))
    save(stage/"factor_receipts.json",captures)
    save(stage/"review.json",dict(decisions=len(dates),eligible_decisions=int(eligible.sum()),
         common_cells=int(common.sum().sum()),min_names=int(common.sum(axis=1).min()),max_names=int(common.sum(axis=1).max()),
         source_and_quote_hashes={str(p):sha(p) for p in used_files},missing_input_reasons=exclusions,
         forward_windows_censored_for_nonordinary_actions=True,future_perturbation_invariant=True))
    save(stage/"issuer_months.json",review)
    for key,x in scores.items():
        x.to_csv(stage/f"{key}.csv",index_label="date")
    print("HK_FACTORS",len(captures),int(eligible.sum()),int(common.sum().sum()),exclusions,flush=True)


if __name__=="__main__":
    main()
