"""Exercise real native source-contract boundaries; this does not run returns."""
from copy import deepcopy
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd
import yaml

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.loaders.base import validate_ohlc
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from common import HERE, QUOTE, read, save, sha


def config(event):
    sessions = xcals.get_calendar("XNYS").sessions_in_range("2020-01-01","2023-02-28")
    return dict(us_cash_account=True,us_whole_shares=True,interval="1D",
        us_settlement_dates=[str(d.date()) for d in sessions],us_corporate_actions=[event],
        us_unknown_cash_claim_value="zero")


def cash_event(row, **extras):
    return dict(symbol=row["symbol"] + ".US",kind="merger",date=row["processing_date"],legal_date=row["legal_date"],
        last_trade_date=row["last_observed_quote"],amount=float(row["cash"]),pay_date=None,payment_status="unconfirmed",
        cash_currency="USD",cash_entitlement_id=row["symbol"] + "-" + row["legal_date"] + "-common-cash",
        us_known_cash_merger_contract=True,completion_confirmed=True,
        source=row["source"],completion_source=row["source"],cash_amount_source=row["source"],
        completion_available_at=row["SEC_available_at_plus1h"],availability_source=row["source"],
        availability_model="Exact SEC acceptance plus one hour; not broker receipt or historical provider-vintage certification",
        **extras)


def main():
    book = {r["symbol"]:r for r in read(HERE / "event_book.json")["events"]}
    calendar = xcals.get_calendar("XNYS")
    results, supported = [], []
    for symbol in ("TIF","VAR","CERN","CTXS","NLSN","TWTR"):
        row = book[symbol]
        event = cash_event(row)
        expected_pass = symbol == "NLSN"
        result = dict(symbol=symbol,case="cash_only_SEC_plus1h",event=event,
            processing_open=calendar.session_open(row["processing_date"]).isoformat(),
            completion_available_at=row["SEC_available_at_plus1h"],actual_native_account_run=False)
        try:
            GlobalEquityEngine(config(event),market="us")
        except ValueError as error:
            assert not expected_pass and "earlier session-open order" in str(error)
            result.update(status="native_constructor_rejected",reason=str(error))
        else:
            assert expected_pass
            result.update(status="native_constructor_accepted",payment_status="unconfirmed",spendable_cash=0)
            supported.append(event)
        results.append(result)
    # The completed successor has an exact 1:1 whole-share exchange. It needs
    # the actual 8-K12B publication, not the wrong year in the news dateline.
    source, = read(HERE / "runtime/successor_registration_v1/receipts.json")
    assert sha(source["path"]) == source["sha256"]
    known = pd.Timestamp(source["SEC_filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
    assert known < calendar.session_open("2022-03-15")
    hfc = dict(symbol="HFC.US",kind="merger",date="2022-03-15",legal_date="2022-03-14",last_trade_date="2022-03-14",
        amount=0.,child="DINO.US",ratio=1.,source=source["url"],known_at_model=known.isoformat(),
        old_issuer_cik="0000048039",new_issuer_cik="0001915657",share_delivery_model="effective_session_then_native_liquidation",
        broker_delivery_certified=False,payment_status="not_applicable")
    GlobalEquityEngine(config(hfc),market="us")
    quotes = {r["symbol"]:r for r in read(HERE / "runtime/successor_quotes_v2/receipts.json")}
    frame = pd.read_csv(quotes["DINO"]["path"],index_col=0,parse_dates=True,float_precision="round_trip")
    validate_ohlc(frame.loc[["2022-03-15","2022-03-16"]],strategy="raise")
    supported.append(hfc)
    results.append(dict(symbol="HFC",case="whole_successor_source_preflight",status="native_constructor_accepted",
        source=source["url"],source_sha256=source["sha256"],completion_available_at=known.isoformat(),
        processing_open=calendar.session_open("2022-03-15").isoformat(),delivered_quantity_per_whole_parent=1,
        source_quote_dates_verified=["2022-03-15","2022-03-16"],actual_native_account_run=False))
    pbct = book["PBCT"]
    ratio = pbct["ratio_exact"]
    formula = dict(symbol="PBCT.US",child="MTB.US",kind="merger",date="2022-04-04",legal_date="2022-04-01",last_trade_date="2022-04-01",
        amount=0.,ratio=float(pbct["ratio"]),stock_ratio_numerator=ratio["numerator"],stock_ratio_denominator=ratio["denominator"],
        us_stock_merger_cil_contract=True,cash_fraction_source=pbct["CIL_contract"]["source"],
        cash_fraction_policy="five_day_contractual_reference_price",actual_cash_amount=None,fractional_proceeds_known=False,
        completion_published_at=pbct["SEC_acceptance"],completion_available_at=pbct["SEC_available_at_plus1h"],source=pbct["source"],
        completion_source=pbct["source"],stock_entitlement_source=pbct["source"],cash_entitlement_id="PBCT-formula-CIL-20220401",
        cash_currency="USD",pay_date=None,payment_status="unconfirmed",availability_source=pbct["source"],
        availability_model="Exact SEC acceptance plus one hour",completion_confirmed=True,broker_delivery_certified=False,
        stock_delivery_model="effective_session_then_native_liquidation")
    try:
        GlobalEquityEngine(config(formula),market="us")
    except ValueError as error:
        assert "agent-sale" in str(error)
        results.append(dict(symbol="PBCT",case="formula_CIL_not_agent_sale",status="native_constructor_rejected",
            reason=str(error),correct_legal_policy_preserved=True,cash_amount_inferred=False,actual_native_account_run=False))
    else:
        raise AssertionError("Unsupported formula-CIL contract was incorrectly accepted")
    # A cash-only shortcut must not erase the nontradeable ABMD contingent right.
    abmd = deepcopy(book["ABMD"])
    abmd["processing_date"] = "2022-12-22"
    try:
        GlobalEquityEngine(config(cash_event(abmd,contingent_right=True)),market="us")
    except ValueError as error:
        assert "cash-only" in str(error)
        results.append(dict(symbol="ABMD",case="cash_only_shortcut_rejected",status="native_constructor_rejected",
            reason=str(error),contingent_right_not_dropped=True,actual_native_account_run=False))
    else:
        raise AssertionError("ABMD contingent right disappeared from the cash-only contract")
    original = yaml.safe_load(Path(read(QUOTE / "cohort_candidate_review.json")["bridge_path"]).read_text())
    parents = {r["symbol"]:r for r in original["sources"]}
    expected = calendar.sessions_in_range("2019-01-01","2022-12-31")
    for symbol,child,effective,old_class,new_class,old_cik,new_cik in (
        ("HFC","DINO","2022-03-15","Common stock","Common stock","0000048039","0001915657"),
        ("DISCA","WBD","2022-04-11","Discovery Series A common","WBD common","0001437107","0001437107"),
        ("DISCK","WBD","2022-04-11","Discovery Series C common","WBD common","0001437107","0001437107")):
        segments=[]
        for provider,begin,end,cik,share_class,path in ((symbol,"2019-01-01",effective,old_cik,old_class,parents[symbol+".US"]["path"]),
                (child,effective,"2023-01-01",new_cik,new_class,quotes[child]["path"])):
            segments.append(dict(provider_symbol=provider+".US",valid_from=begin,valid_to=end,issuer_cik=cik,
                share_class=share_class,quote_currency="USD",quantity_ratio=1,
                notice_known_at="2021-01-01T00:00:00Z",effective_open=calendar.session_open(effective).isoformat(),
                notice_source="Rejected identity-control case; not an admitted notice",source_path=path,source_sha256=sha(path)))
        try:
            compose_ticker_lineage(symbol+".US",segments,expected)
        except ValueError as error:
            assert "cannot change issuer, share class" in str(error)
            results.append(dict(symbol=symbol,case="different_issuer_or_class_not_alias",status="native_input_rejected",
                reason=str(error),control_only_not_a_claim_of_notice_availability=True))
        else:
            raise AssertionError("A changed issuer/class was admitted as an unchanged-share alias")
    save(HERE / "native_preflight.json",dict(cases=results,
        constructor_acceptances=sum(r["status"] == "native_constructor_accepted" for r in results),
        preserved_rejections=sum(r["status"] != "native_constructor_accepted" for r in results),
        supported_source_contract_candidates=supported, actual_native_accounts_run=0,actual_benches=0,
        factor_analysis_calls=0,full_strategy_universe_ready=False,production_eligible=False))
    print("NATIVE_EVENT_PREFLIGHT",len(results),"cases",2,"schema acceptances",flush=True)


if __name__ == "__main__": main()
