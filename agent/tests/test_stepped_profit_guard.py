"""Source-tier boundaries, native gap execution and unchanged legacy mode."""

from dataclasses import asdict

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.engines.equity_profit_guard import observe_stepped_profit


def state():
    return {"armed":False,"pending":False,"peak":None,"allowance":None,"arm_date":None}


@pytest.mark.parametrize("pnl,locked", [(199,None),(200,None),(201,70),(250,70),(251,150),(400,150),(401,250)])
def test_strict_source_thresholds_in_native_campaign_dollars(pnl,locked):
    s=state()
    observe_stepped_profit(s,pnl,1000,"2024-01-02")
    assert s.get("locked_pnl")==locked and s["armed"]==(locked is not None)


def test_floor_ratchets_and_pending_cannot_be_undone_by_recovery():
    s=state()
    for day,pnl in enumerate([201,260,220,450,240,500]):
        observe_stepped_profit(s,pnl,1000,str(day))
        if day==2:
            assert s["locked_pnl"]==150 and not s["pending"]
    assert s["locked_pnl"]==250 and s["pending"] and s["peak"]==500 and s["arm_date"]=="0"


def setup(mode="stepped20_25_40"):
    dates=pd.bdate_range("2024-06-03",periods=7)
    cfg={"initial_cash":1000,"us_cash_account":True,"us_whole_shares":True,
        "position_adjustment":"rebalance","slippage_us":0,"equity_profit_guard":True,
        "equity_profit_guard_mode":mode,"rebalance_mask":[str(dates[i].date()) for i in [0,4]],
        "us_settlement_dates":[str(d.date()) for d in pd.bdate_range("2024-05-01","2024-07-01")]}
    frame=pd.DataFrame({"open":[100,121,126,141,50,50,50],"close":[120,126,141,124,50,50,50],
        "high":200,"low":40,"volume":100000},index=dates)
    return dates,cfg,{"A.US":frame},pd.DataFrame({"A.US":1.},index=dates)


def run(dates,cfg,frames,targets):
    engine=GlobalEquityEngine(cfg)
    engine._execute_bars(dates,frames,pd.DataFrame({s:f.close for s,f in frames.items()}),targets,list(frames),
        rebalance_selector=lambda scores,held:{s:v for s,v in scores.items() if v>0})
    return engine


def test_daily_observation_then_next_native_open_not_floor_fill_or_same_day_reentry():
    dates,cfg,frames,targets=setup()
    engine=run(dates,cfg,frames,targets)
    observed=[r for r in engine._profit_guard_journal if r["event"]=="observe"]
    assert not observed[0]["armed"]  # exactly20%,not strictly greater
    assert observed[1]["locked_pnl"]==150 and observed[2]["locked_pnl"]==250
    assert observed[3]["pending"]
    fill=next(f for f in engine.fill_records if f.reason=="profit_guard")
    assert fill.timestamp==dates[4] and fill.execution_price==50 and fill.signed_quantity==-10
    assert engine.trades[0].pnl==-500  # overnight gap can lose despite a positive lock
    assert not any(f.timestamp==dates[4] and f.signed_quantity>0 for f in engine.fill_records)


def test_implicit_and_explicit_legacy_mode_have_identical_financial_and_guard_evidence():
    dates,cfg,frames,targets=setup("half_arm_gain")
    explicit=run(dates,cfg,frames,targets)
    cfg.pop("equity_profit_guard_mode")
    implicit=run(dates,cfg,frames,targets)
    assert [asdict(f) for f in explicit.fill_records]==[asdict(f) for f in implicit.fill_records]
    assert explicit._cash_journal==implicit._cash_journal and explicit._profit_guard_journal==implicit._profit_guard_journal


def test_future_price_changes_do_not_change_committed_observations_or_fills():
    dates,cfg,frames,targets=setup()
    original=run(dates,cfg,frames,targets)
    frames["A.US"].loc[dates[4]:,["open","close"]]*=7
    changed=run(dates,cfg,frames,targets)
    assert [r for r in original._profit_guard_journal if r["date"]<str(dates[4].date())]==[
        r for r in changed._profit_guard_journal if r["date"]<str(dates[4].date())]


@pytest.mark.parametrize("mode",[None,False,1,"unknown",[],{}])
def test_unknown_modes_rejected(mode):
    _,cfg,_,_=setup(mode)
    with pytest.raises(ValueError,match="mode"):
        GlobalEquityEngine(cfg)
