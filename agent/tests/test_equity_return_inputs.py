"""Legal entitlement values, missing cash, source clocks and no-future quotes."""
from copy import deepcopy
import hashlib

import pandas as pd
import pytest

from backtest.loaders.equity_return_inputs import reviewed_event_return_components,compose_reviewed_successor_quotes


SESSIONS=pd.DatetimeIndex(["2020-03-31","2020-04-01","2020-04-02"])


def fixture(tmp_path):
    fact=tmp_path/"terms.txt";fact.write_text("fixture sourced distribution")
    source=dict(source_path=str(fact),source_sha256=hashlib.sha256(fact.read_bytes()).hexdigest())
    parent=dict(security_id="parent",issuer_cik="0000000001",share_class="Common",security_type="common_stock",quote_currency="USD")
    child=dict(security_id="child",issuer_cik="0000000002",share_class="Common",security_type="common_stock",quote_currency="USD")
    pq=tmp_path/"parent.csv";pd.DataFrame({"close":[100.,80.,800.]},index=SESSIONS).to_csv(pq,index_label="date")
    cq=tmp_path/"child.csv";pd.DataFrame({"close":[5.,40.,400.]},index=SESSIONS).to_csv(cq,index_label="date")
    def quote(identity,path,date):
        return {**identity,"date":date,"source_path":str(path),"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "known_at":date+"T21:00:00Z","price_basis":"reviewed_nominal_candidate","unit_review_source":"fixture nominal units"}
    event={**source,"event_id":"one-parent-plus-half-child","kind":"distribution","date":"2020-04-01",
        "previous_session":"2020-03-31","previous_security_id":"parent","legal_terms_reviewed":True,
        "legal_ratio_source":"fixture exact signed terms","terms_known_at":"2020-03-30T21:00:00Z",
        "legs":[{**parent,"quantity_numerator":1,"quantity_denominator":1},{**child,"quantity_numerator":1,"quantity_denominator":2}]}
    zero={**source,"status":"reviewed","amount_per_previous_share":0.,"currency":"USD","known_at":"2020-04-01T21:00:00Z"}
    return dict(event=event,previous_quote=quote(parent,pq,"2020-03-31"),
        end_quotes={"parent":quote(parent,pq,"2020-04-01"),"child":quote(child,cq,"2020-04-01")},
        ordinary_cash=zero,cash_consideration=zero,sessions=SESSIONS,as_of="2020-04-02T21:00:00Z")


def run(data):return reviewed_event_return_components(data["event"],**{k:v for k,v in data.items() if k!="event"})


def test_distribution_conserves_economic_value_without_creating_fractional_fill(tmp_path):
    data=fixture(tmp_path);frozen=deepcopy(data);r=run(data)
    assert r["gross_security_return"]==0. and r["stock_value_per_previous_share"]==100.
    assert r["legs"][1]["economic_stock_value"]==20.
    assert r["account_cash_created"]==0. and not r["broker_delivery_certified"]
    assert r["complete_return"]
    pd.testing.assert_index_equal(data["sessions"],frozen["sessions"])
    assert {k:v for k,v in data.items() if k!="sessions"}=={k:v for k,v in frozen.items() if k!="sessions"}


@pytest.mark.parametrize("missing",["ordinary_cash","cash_consideration"])
def test_unknown_cash_is_not_zero_and_stock_components_remain_inspectable(tmp_path,missing):
    data=fixture(tmp_path);data[missing]={"status":"unknown"};r=run(data)
    assert r["gross_security_return"] is None and not r["complete_return"]
    assert r["stock_value_per_previous_share"]==100. and r["incomplete_reason"]=="cash_terms_unknown"


def test_source_known_later_is_not_available_at_earlier_factor_observation(tmp_path):
    data=fixture(tmp_path);data["event"]["terms_known_at"]="2020-04-02T20:00:00Z"
    data["as_of"]="2020-04-01T21:00:00Z";r=run(data)
    assert r["gross_security_return"] is None and r["stock_value_per_previous_share"] is None
    assert r["incomplete_reason"]=="facts_not_available_by_asof"
    data["as_of"]="2020-04-02T21:00:00Z";assert run(data)["gross_security_return"]==0.


def test_future_rows_cannot_change_a_previous_event_value(tmp_path):
    data=fixture(tmp_path);before=run(data)
    for quote in data["end_quotes"].values():
        p=quote["source_path"];frame=pd.read_csv(p,index_col=0);frame.loc["2020-04-02","close"]*=999
        frame.to_csv(p,index_label="date");quote["source_sha256"]=hashlib.sha256(open(p,"rb").read()).hexdigest()
    data["previous_quote"]["source_sha256"]=data["end_quotes"]["parent"]["source_sha256"]
    after=run(data)
    assert before["gross_security_return"]==after["gross_security_return"]==0.


def test_explicit_cash_is_per_old_share_and_not_a_share_conversion_factor(tmp_path):
    data=fixture(tmp_path);data["ordinary_cash"]={**data["ordinary_cash"],"amount_per_previous_share":2.}
    assert run(data)["gross_security_return"]==pytest.approx(.02)


def test_one_to_one_successor_can_change_issuer_class_and_unchanged_ticker_is_not_an_alias(tmp_path):
    data=fixture(tmp_path);data["event"].update(kind="successor",legs=[{**data["event"]["legs"][1],"quantity_denominator":1}])
    data["end_quotes"]["child"]["security_type"]="ordinary_shares"
    data["event"]["legs"][0]["security_type"]="ordinary_shares"
    assert run(data)["gross_security_return"]==pytest.approx(-.6)
    data["event"]["legs"][0].update(quantity_numerator=2)
    with pytest.raises(ValueError):run(data)


@pytest.mark.parametrize("bad",[True,0,-1,1.5])
def test_legal_ratios_require_positive_integer_terms(tmp_path,bad):
    data=fixture(tmp_path);data["event"]["legs"][1]["quantity_numerator"]=bad
    with pytest.raises(ValueError):run(data)


@pytest.mark.parametrize("problem",["future_quote","wrong_issuer","adjusted_quote","missing_child","duplicate_leg",
    "no_retained_parent","changed_parent_quantity","source_drift","early_quote_clock","gap_previous_price"])
def test_rejects_wrong_security_units_sources_dates_and_entitlement_structure(tmp_path,problem):
    d=fixture(tmp_path)
    if problem=="future_quote":d["end_quotes"]["child"]["date"]="2020-04-02"
    elif problem=="wrong_issuer":d["end_quotes"]["child"]["issuer_cik"]="0000000003"
    elif problem=="adjusted_quote":d["end_quotes"]["child"]["price_basis"]="provider_quote"
    elif problem=="missing_child":del d["end_quotes"]["child"]
    elif problem=="duplicate_leg":d["event"]["legs"].append(deepcopy(d["event"]["legs"][1]))
    elif problem=="no_retained_parent":d["event"]["legs"]=d["event"]["legs"][1:]
    elif problem=="changed_parent_quantity":d["event"]["legs"][0]["quantity_numerator"]=2
    elif problem=="source_drift":d["event"]["source_sha256"]="0"*64
    elif problem=="early_quote_clock":d["end_quotes"]["child"]["known_at"]="2020-04-01T12:00:00Z"
    elif problem=="gap_previous_price":d["event"]["previous_session"]="2020-03-30"
    with pytest.raises(ValueError):run(d)


def successor_fixture(tmp_path):
    d=fixture(tmp_path)
    d["event"].update(kind="successor",legs=[{**d["event"]["legs"][1],"quantity_denominator":1}])
    old={**d["previous_quote"],"provider_symbol":"A.US","valid_from":"2020-03-31","valid_to":"2020-04-01"}
    new={**d["end_quotes"]["child"],"provider_symbol":"B.US","valid_from":"2020-04-01","valid_to":"2020-04-03"}
    for q in (old,new):
        p=q["source_path"];f=pd.read_csv(p,index_col=0)
        f["open"]=f.close;f["high"]=f.close+1;f["low"]=f.close-1;f["volume"]=1000
        f=f[["open","high","low","close","volume"]];f.to_csv(p,index_label="date")
        q["source_sha256"]=hashlib.sha256(open(p,"rb").read()).hexdigest()
    return d,old,new


def test_successor_composition_keeps_identity_epochs_and_cannot_claim_total_return(tmp_path):
    d,old,new=successor_fixture(tmp_path)
    f,r=compose_reviewed_successor_quotes("A.US",old,new,d["event"],sessions=SESSIONS,as_of=d["as_of"])
    assert f.close.tolist()==[100.,40.,400.]
    assert [x["issuer_cik"] for x in r["segments"]]==["0000000001","0000000002"]
    assert r["identity_conversion_not_same_share_alias"] and r["requires_owning_account_action"]
    assert r["event_components"]["gross_security_return"] is None
    assert not r["total_return_inputs_completed"]


@pytest.mark.parametrize("problem",["gap","wrong_boundary","bad_quote","drift","quantity_change","early_asof"])
def test_successor_composition_rejects_holes_wrong_identity_and_future_sources(tmp_path,problem):
    d,old,new=successor_fixture(tmp_path)
    if problem=="gap":old["valid_from"]="2020-04-01"
    elif problem=="wrong_boundary":new["valid_from"]="2020-04-02"
    elif problem=="bad_quote":
        p=new["source_path"];f=pd.read_csv(p,index_col=0);f["high"]=1;f.to_csv(p,index_label="date")
        new["source_sha256"]=hashlib.sha256(open(p,"rb").read()).hexdigest()
    elif problem=="drift":new["source_sha256"]="0"*64
    elif problem=="quantity_change":d["event"]["legs"][0]["quantity_numerator"]=2
    elif problem=="early_asof":d["as_of"]="2020-04-01T21:00:00Z"
    with pytest.raises(ValueError):compose_reviewed_successor_quotes("A.US",old,new,d["event"],sessions=SESSIONS,as_of=d["as_of"])
