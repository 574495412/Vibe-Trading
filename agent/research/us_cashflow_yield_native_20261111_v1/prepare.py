"""Read back filed numerator and share evidence before native factor evaluation."""
from collections import Counter
from decimal import Decimal
import importlib.util
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from freeze import PRIOR, FINANCIAL
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors

spec = importlib.util.spec_from_file_location("prior_admitted_returns", PRIOR/"prepare.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
bind, frame = prior.bind, prior.frame

FIELDS = {"cfo":"fund:annual_operating_cash_flow","capex":"fund:annual_cash_capex","value":"fund:reported_market_value"}


def check_cashflow(row, issuer, day, asof, max_age):
    accession = row["annual_accession"]
    state = issuer["states"][day]
    assert state["accession"]==accession and state["status"]!="UNKNOWN"
    annual = issuer["annual_records"][accession]
    assert pd.Timestamp(annual["available_at"])<=asof
    if (asof.date()-pd.Timestamp(annual["period_end"]).date()).days>max_age:
        return None
    assert not annual["annual_start_conflict"]
    assert 330 <= (pd.Timestamp(annual["period_end"])-pd.Timestamp(annual["annual_start"])).days <= 400
    result = {}
    for field,value in row["annual_numerators"].items():
        assert field in ("cfo","capex")
        fact = annual["fields"][field]
        assert fact["status"]=="AVAILABLE" and fact["unit"]=="USD"
        assert fact["start"]==annual["annual_start"] and fact["end"]==annual["period_end"]
        assert all(r["accn"]==accession and Decimal(str(r["val"]))==Decimal(value) for r in fact["source_rows"])
        assert Decimal(fact["value"])==Decimal(value)
        result[field]=Decimal(value)
    return result


def prepare_cashflow(protocol, input_paths, item, base, dates, hashes):
    settings = protocol["admission"]
    features = read(input_paths["share_features"])
    limits = Counter()
    data = {field:base*np.nan for field in FIELDS}
    raw_sources = yaml.safe_load(Path(item["bridge"]).read_text())["sources"]
    quotes = {}
    for raw in raw_sources:
        if raw["symbol"] in base:
            path = bind(hashes,raw["path"],item["input_hashes"][raw["path"]])
            quotes[raw["symbol"]] = frame(path,usecols=["date","close"]).close.reindex(dates)
    calendar = xcals.get_calendar("XNYS", start=dates.min(), end=dates.max())
    issuer_cache = {}
    cells = []
    for date in dates:
        day = str(date.date())
        expected_clock = calendar.session_close(date)+pd.Timedelta(minutes=5)
        candidates = features[day]
        for cik,row in candidates.items():
            if len(row["symbols"])!=1:
                limits["ambiguous_share_class"]+=1
                continue
            symbol = row["symbols"][0]+".US"
            if symbol not in quotes or pd.isna(base.at[date,symbol]):
                continue
            if row["sector"] in settings["exclude_sectors"]:
                limits["sector_excluded"]+=1
                continue
            if row["market_value_proxy"] is None or row["values"]["OCFY"] is None:
                limits["valuation_unavailable"]+=1
                continue
            share = row["reported_shares"]
            rolled = row["rolled_shares"]
            assert row["market_proxy_unknown_reason"] is None and row["lifecycle_exclusion"] is None
            asof = pd.Timestamp(row["asof"])
            assert asof==expected_clock
            assert share["status"]=="AVAILABLE_REPORTED_SHARES" and share["unit"]=="shares"
            assert pd.Timestamp(share["available_at"])<=asof and rolled["status"]=="AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES"
            assert 0<=share["age_days"]<=settings["reported_shares_max_age_days"]
            quantity = Decimal(share["value"])
            for event in rolled["events"]:
                assert share["observation_date"]<event["session"]<=day and event["kind"]=="INTEGER_FORWARD_SPLIT_MODEL"
                quantity*=Decimal(event["ratio"])
            assert quantity==Decimal(rolled["value"]) and quantity>0
            old_price = Decimal(row["nominal_quote"])
            raw_price = float(quotes[symbol].at[date])
            if not np.isfinite(raw_price) or not np.isclose(raw_price,float(old_price),rtol=settings["quote_relative_tolerance"],atol=0):
                limits["nominal_execution_quote_mismatch"]+=1
                continue
            market_value = quantity*old_price
            assert market_value==Decimal(row["market_value_proxy"])
            if cik not in issuer_cache:
                issuer_path = bind(hashes,FINANCIAL/f"{cik}.json")
                issuer_cache[cik] = read(issuer_path)
            values = check_cashflow(row,issuer_cache[cik],day,asof,settings["max_annual_period_age_days"])
            if values is None:
                limits["annual_cashflow_stale"]+=1
                continue
            cfo = values["cfo"]
            assert Decimal(row["values"]["OCFY"])==cfo/market_value
            data["value"].at[date,symbol]=float(market_value)
            data["cfo"].at[date,symbol]=float(cfo)
            if "capex" in values and values["capex"]>=0:
                capex = values["capex"]
                assert Decimal(row["values"]["FCFY"])==(cfo-capex)/market_value
                data["capex"].at[date,symbol]=float(capex)
            else:
                limits["cash_capex_unknown"]+=1
            cells.append(dict(date=day,symbol=symbol,cik=cik,annual_accession=row["annual_accession"],
                              share_accession=share["accession"],market_value=str(market_value),
                              cfo=str(cfo),capex=str(values["capex"]) if "capex" in values else None))
    return data, limits, cells


def main():
    out = HERE/"runtime/inputs_US_recent_v2"
    out.mkdir(parents=True)
    protocol=read(HERE/"protocol.json")
    assert sha(HERE/"protocol.json")==read(HERE/"freeze_receipt.json")["protocol_sha256"]
    hashes={}
    paths={key:bind(hashes,r["path"],r["sha256"]) for key,r in protocol["inputs"].items()}
    old=read(paths["prior_protocol"])
    old_paths={key:bind(hashes,r["path"],r["sha256"]) for key,r in old["inputs"].items()}
    item=read(paths["prior_prepared"])["markets"]["US"]
    base=frame(bind(hashes,item["scores"]["baseline"]["path"],item["scores"]["baseline"]["sha256"])).rename_axis(index=None,columns=None)
    dates=base.index
    rules=protocol["cohorts"]["US_recent"]
    assert list(dates.strftime("%Y-%m-%d"))==item["calendars"]["monthly"]["decisions"]
    cfg=read(bind(hashes,item["base_config"],item["base_config_sha256"]))
    early=read(old_paths["restored_early"])["markets"]["US"]
    early_cfg=read(bind(hashes,early["base_config"],early["base_config_sha256"]))
    close,returns,actions,raw=prior.market_inputs("US",old_paths,cfg,early_cfg["us_corporate_actions"],hashes)
    data,limits,accepted=prepare_cashflow(protocol,paths,item,base,dates,hashes)
    inputs={FIELDS[key]:value for key,value in data.items()}
    registry=Registry()
    assert registry.health()["failed"]==0
    ocf,fcf=[registry.compute(protocol["factors"][name],inputs) for name in ("ocfy","fcfy")]
    np.testing.assert_allclose(ocf,data["cfo"]/data["value"],equal_nan=True)
    np.testing.assert_allclose(fcf,(data["cfo"]-data["capex"])/data["value"],equal_nan=True)
    split=pd.Timestamp(rules["replay_split"])
    future={key:value.where(value.index.to_series()<split,value*-9,axis=0) for key,value in inputs.items()}
    for name,panel in (("ocfy",ocf),("fcfy",fcf)):
        recomputed=registry.compute(protocol["factors"][name],future)
        pd.testing.assert_frame_equal(panel.loc[dates<split],recomputed.loc[dates<split])
    common=base.notna() & ocf.notna() & fcf.notna()
    assert common.sum(axis=1).min()>=rules["top_k"]
    base_rank=base.where(common).rank(axis=1,pct=True)
    scores={"baseline":base_rank,"raw_ocfy":ocf.where(common),"raw_fcfy":fcf.where(common)}
    for policy,factor in (("ocfy_blend",ocf),("fcfy_blend",fcf)):
        rank=factor.where(common).rank(axis=1,pct=True)
        scores[policy]=combine_factors({"base":base_rank,"value":rank},method="explicit",
                            weights={"base":.75,"value":.25},standardize=False).composite.where(common)
        pd.testing.assert_frame_equal(scores[policy],base_rank*.75+rank*.25)
    labels,censored=prior.shared.future_labels("US",close,returns,actions,raw,cfg,dates)
    labels={key:(value.where(common),end) for key,(value,end) in labels.items()}
    receipts=prior.shared.run_factor_analysis(out,scores,labels,dates,split)
    assert len(receipts)==30
    save(out/"factor_receipts.json",receipts)
    save(out/"input_review.json",dict(eligible_cells=int(base.notna().sum().sum()),common_cells=int(common.sum().sum()),
         operating_yield_cells=int(ocf.notna().sum().sum()),monthly_pool_min=int(common.sum(axis=1).min()),
         monthly_pool_max=int(common.sum(axis=1).max()),unavailable=dict(limits),formula_cells_checked=len(accepted),
         future_perturbation_passed=True,financial_exclusions=protocol["admission"]["exclude_sectors"]))
    save(out/"admitted_issuer_months.json",accepted)
    save(out/"censored_labels.json",censored)
    item["scores"]={}
    for policy in rules["policies"]:
        path=out/f"{policy}.csv"
        scores[policy].to_csv(path,index_label="date")
        bind(hashes,path)
        item["scores"][policy]={"path":str(path),"sha256":hashes[str(path)]}
    for p in [Path(__file__),HERE/"protocol.json",HERE/"freeze_receipt.json",Path(prior.__file__),
              Path(prior.shared.__file__), ROOT/"agent/src/quantlib/combination.py",ROOT/"agent/src/tools/factor_analysis_tool.py",
              *[ROOT/f"agent/src/factors/zoo/core/{id_.removeprefix('core_')}.py" for id_ in protocol["factors"].values()]]:
        bind(hashes,p)
    (out/"protocol.json").write_bytes((HERE/"protocol.json").read_bytes())
    save(out/"prepared.json",dict(cohort="US_recent",protocol_sha256=sha(HERE/"protocol.json"),
                                   markets={"US":item},source_and_input_hashes=hashes))
    print("PREPARED",len(receipts),int(common.sum().sum()),dict(limits),flush=True)


if __name__=="__main__":
    main()
