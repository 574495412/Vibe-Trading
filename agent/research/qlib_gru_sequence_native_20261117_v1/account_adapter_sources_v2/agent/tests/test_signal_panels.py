"""Local score adapter engineering tests; no research return/bench claims."""
import hashlib
import json
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.signal_panels import PanelRankingSignalEngine,carry_monthly_budgets,read_score_panel


def inputs():
    dates=pd.date_range('2024-06-03',periods=5,freq='B')
    panel=pd.DataFrame([[3.,2.,1.],[1.,2.,3.],[9.,2.,3.],[3.,2.,1.]],index=dates[:-1],columns=['A.US','B.US','C.US'])
    schedule=carry_monthly_budgets(panel.index,{'2024-06-03':('2024-05-31',.8)})
    frames={s:pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.,volume=1000.),index=dates) for s in panel.columns}
    return dates,panel,schedule,frames


def test_local_panel_hash_roundtrip_and_mutation_rejection(tmp_path):
    _,panel,_,_=inputs();panel.iloc[0,0]=1/3;path=tmp_path/'scores.csv';panel.to_csv(path)
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    pd.testing.assert_frame_equal(read_score_panel(path,sha),panel,check_exact=True,check_freq=False)
    path.write_text(path.read_text()+'\n')
    with pytest.raises(ValueError,match='SHA256 mismatch'):read_score_panel(path,sha)
    with pytest.raises(ValueError,match='Exact source'):read_score_panel(path,'')


def test_daily_budget_carry_uses_source_on_its_first_execution_only():
    cal=xcals.get_calendar('XNYS',start='2024-05-01',end='2024-08-01')
    decisions=cal.sessions_in_range('2024-05-31','2024-07-02')
    mapping={'2024-06-03':('2024-05-31',.8),'2024-07-01':('2024-06-28',.5)}
    schedule=carry_monthly_budgets(decisions,mapping)
    assert schedule.loc['2024-06-28','budget']==.8
    assert schedule.loc['2024-07-01','budget']==.5
    assert schedule.loc['2024-07-01','decision']==pd.Timestamp('2024-06-28')
    assert schedule.loc['2024-07-01','budget_observation']==pd.Timestamp('2024-06-28')
    altered=carry_monthly_budgets(decisions,{**mapping,'2024-07-01':('2024-06-28',1.)})
    pd.testing.assert_frame_equal(schedule.loc[:'2024-06-28'],altered.loc[:'2024-06-28'],check_exact=True)
    prefix=carry_monthly_budgets(decisions[decisions<'2024-06-28'],dict(list(mapping.items())[:1]))
    pd.testing.assert_frame_equal(prefix,schedule.loc[prefix.index],check_exact=True)


def test_unsupported_budget_clock_and_missing_history_reject():
    _,panel,_,_=inputs()
    with pytest.raises(ValueError,match='No previously'):
        carry_monthly_budgets(panel.index,{'2024-06-10':('2024-06-07',.8)})
    with pytest.raises(ValueError,match='Earlier dated'):
        carry_monthly_budgets(panel.index,{'2024-06-03':('2024-06-03',.8)})
    with pytest.raises(ValueError,match='next XNYS'):
        carry_monthly_budgets(panel.index,{'2024-06-04':('2024-05-31',.8)})


@pytest.mark.parametrize('bad',['same_day','future_budget','leverage','missing_budget','missing_session'])
def test_panel_schedule_cannot_shift_to_current_or_future_information(bad):
    _,panel,schedule,_=inputs()
    if bad=='same_day':schedule.iloc[0,schedule.columns.get_loc('decision')]=schedule.index[0]
    elif bad=='future_budget':schedule.iloc[0,schedule.columns.get_loc('budget_observation')]=schedule.index[0]
    elif bad=='leverage':schedule.iloc[0,schedule.columns.get_loc('budget')]=1.1
    elif bad=='missing_budget':schedule.iloc[0,schedule.columns.get_loc('budget')]=np.nan
    else:panel=panel.drop(panel.index[1]);schedule=schedule.drop(schedule.index[1])
    with pytest.raises(ValueError,match='Next-XNYS|Complete XNYS'):
        PanelRankingSignalEngine(panel,schedule,top_k=2)


@pytest.mark.parametrize('missing',['missing_row','unknown_close','nonpositive_close'])
def test_observed_price_mask_and_true_future_prefix_invariance(missing):
    dates,panel,schedule,frames=inputs()
    if missing=='missing_row':frames['C.US']=frames['C.US'].drop(dates[0])
    else:frames['C.US'].loc[dates[0],'close']=np.nan if missing=='unknown_close' else 0.
    original=PanelRankingSignalEngine(panel,schedule,top_k=2).generate(frames)
    changed=panel.copy();changed.loc[dates[0],'C.US']=99999
    unobserved=PanelRankingSignalEngine(changed,schedule,top_k=2).generate(frames)
    for s in frames:pd.testing.assert_series_equal(original[s],unobserved[s],check_exact=True)
    cutoff=dates[1];changed=panel.copy();changed.loc[changed.index>cutoff]*=-21
    future=PanelRankingSignalEngine(changed,schedule,top_k=2).generate(frames)
    prefix=PanelRankingSignalEngine(panel.loc[:cutoff],schedule.loc[:dates[2]],top_k=2).generate({s:f.loc[:cutoff] for s,f in frames.items()})
    for s in frames:
        pd.testing.assert_series_equal(original[s].loc[:cutoff],future[s].loc[:cutoff],check_exact=True)
        pd.testing.assert_series_equal(original[s].loc[:cutoff],prefix[s],check_exact=True)


def test_holdings_protection_and_unknown_flat_forecasts_do_not_fake_cash():
    dates,panel,schedule,frames=inputs();model=PanelRankingSignalEngine(panel,schedule,top_k=2,n_drop=1)
    weights=model.select_rebalance_targets_at({'A.US':.1,'B.US':.2,'C.US':.3},{'A.US','B.US'},dates[1])
    assert weights=={'B.US':.4,'C.US':.4}
    assert model.select_rebalance_targets_at({'A.US':.3,'B.US':.2,'C.US':.1},{'A.US','B.US'},dates[1])=={'A.US':.4,'B.US':.4}
    with pytest.raises(ValueError,match='Insufficient'):
        model.select_rebalance_targets_at(dict.fromkeys(panel.columns,0.),set(),dates[1])
    flat=panel.copy();flat.loc[dates[0]]=1.
    with pytest.raises(ValueError,match='nondegenerate'):
        PanelRankingSignalEngine(flat,schedule,top_k=2).generate(frames)


def test_actual_native_engine_uses_next_open_and_funded_holdings(tmp_path):
    from backtest.engines.global_equity import GlobalEquityEngine
    dates,panel,schedule,frames=inputs();calls=[]
    class Signal(PanelRankingSignalEngine):
        def select_rebalance_targets_at(self,scores,held,timestamp):
            calls.append((timestamp,scores.copy(),held))
            return super().select_rebalance_targets_at(scores,held,timestamp)
    class Loader:
        def fetch(self,*args,**kwargs):return frames
    cal=xcals.get_calendar('XNYS',start='2024-05-01',end='2024-07-01')
    cfg=dict(codes=list(frames),start_date='2024-06-03',end_date='2024-06-07',evaluation_start_date='2024-06-04',
        initial_cash=10000,source='local',position_adjustment='rebalance',leverage=1,us_cash_account=True,
        us_settlement_dates=[str(d.date()) for d in cal.sessions],us_whole_shares=True,us_complete_buy_allocation=True,
        us_commission=.003,us_minimum_fee=1.,slippage_us=.001,rebalance_mask=[str(d.date()) for d in schedule.index])
    first=tmp_path/'primary';first.mkdir();GlobalEquityEngine(cfg).run_backtest(cfg,Loader(),Signal(panel,schedule,top_k=2),first)
    positions=pd.read_csv(first/'artifacts/positions.csv',index_col=0,parse_dates=True)
    assert [c[0] for c in calls]==list(schedule.index)
    assert calls[0][2]==frozenset()
    assert calls[0][1]['A.US']==pytest.approx(.5)
    for i,(_,_,held) in enumerate(calls[1:],1):
        previous=positions.loc[schedule.index[i-1]]
        assert held==frozenset(previous[previous>0].index)
    fills=[json.loads(line) for line in(first/'artifacts/fills.jsonl').read_text().splitlines()]
    assert fills and all(fill['fee']>0 for fill in fills)
    assert all(fill['signed_quantity']%1==0 for fill in fills)
    assert min(pd.Timestamp(fill['timestamp']) for fill in fills)==dates[1]
    # Modify a real later score row; preserve all native execution evidence
    # before its next-session use, without simulating another account engine.
    changed=panel.copy();changed.loc[dates[-2],'C.US']=100.
    later=tmp_path/'future';later.mkdir();GlobalEquityEngine(cfg).run_backtest(cfg,Loader(),Signal(changed,schedule,top_k=2),later)
    for filename in ['equity.csv','positions.csv','target_positions.csv']:
        a=pd.read_csv(first/'artifacts'/filename,index_col=0,parse_dates=True)
        b=pd.read_csv(later/'artifacts'/filename,index_col=0,parse_dates=True)
        pd.testing.assert_frame_equal(a.loc[:dates[-2]],b.loc[:dates[-2]],check_exact=True)
