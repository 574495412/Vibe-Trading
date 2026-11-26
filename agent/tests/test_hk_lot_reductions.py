"""Dated native lot sizing with unchanged share and cash accounting."""
from dataclasses import asdict
from hashlib import sha256
import copy
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine


@pytest.fixture
def config(tmp_path):
    source=tmp_path/'notice.txt';source.write_text('Synthetic test: lot5 to1, no share conversion')
    event=dict(symbol='02840.HK',old_lot=5,new_lot=1,effective_date='2025-06-30',known_at='2025-05-30T17:31:00+08:00',
        shares_unchanged=True,source='synthetic test notice',source_file=str(source),source_sha256=sha256(source.read_bytes()).hexdigest())
    return dict(initial_cash=100000,interval='1D',position_adjustment='rebalance',hk_cash_account=True,
        hk_require_explicit_lots=True,hk_lot_sizes={'2840.HK':5},hk_board_lot_reductions=[event],
        hk_settlement_dates=['2025-06-26','2025-06-27','2025-06-30','2025-07-02','2025-07-03','2025-07-04','2025-07-07'],
        hk_all_in_fee_bps=0.,hk_minimum_fee=0.,slippage_hk=0.)


def test_only_effective_and_later_sessions_use_new_lot(config):
    engine=GlobalEquityEngine(config,market='hk');engine._active_symbol='2840.HK'
    engine._bar_ts=pd.Timestamp('2025-06-27');assert engine.round_size(7,100)==5
    engine._bar_ts=pd.Timestamp('2025-06-30');assert engine.round_size(7,100)==7
    engine._bar_ts=pd.Timestamp('2025-07-02');assert engine.round_size(7,100)==7


@pytest.mark.parametrize('field,value',[('new_lot',3),('old_lot',10),('new_lot',True),('shares_unchanged',False),('known_at','2025-06-30T10:00:00+08:00'),('known_at','2025-05-30T17:31:00')])
def test_invalid_reduction_or_late_clock_rejects(config,field,value):
    config['hk_board_lot_reductions'][0][field]=value
    with pytest.raises(ValueError):GlobalEquityEngine(config,market='hk')


def test_wrong_source_or_duplicate_event_rejects(config):
    cfg=copy.deepcopy(config);cfg['hk_board_lot_reductions'][0]['source_sha256']='0'*64
    with pytest.raises(ValueError,match='source bytes'):GlobalEquityEngine(cfg,market='hk')
    config['hk_board_lot_reductions']*=2
    with pytest.raises(ValueError):GlobalEquityEngine(config,market='hk')


def test_default_off_keeps_static_lot_and_diagnostics(config):
    config.pop('hk_board_lot_reductions');engine=GlobalEquityEngine(config,market='hk');engine._active_symbol='2840.HK'
    engine._bar_ts=pd.Timestamp('2026-01-01');assert engine.round_size(7,100)==5
    assert engine._engine_diagnostics()=={}


def test_known_future_change_cannot_resize_pre_effective_orders(config):
    dates=pd.DatetimeIndex(['2025-06-26','2025-06-27','2025-06-30','2025-07-02'])
    q=pd.DataFrame({'open':100.,'close':100.,'volume':100000.},index=dates)
    weights=pd.DataFrame({'2840.HK':[0.,.007,.007,.007]},index=dates)
    first=GlobalEquityEngine(config,market='hk');first._execute_bars(dates,{'2840.HK':q},q[['close']].rename(columns={'close':'2840.HK'}),weights,['2840.HK'])
    buys=[f for f in first.fill_records if f.signed_quantity>0]
    assert any(f.timestamp==pd.Timestamp('2025-06-27') and f.signed_quantity==5 for f in buys)
    assert any(f.timestamp==pd.Timestamp('2025-06-30') and f.signed_quantity==2 for f in buys)
    # No source notice can create or multiply held shares by itself.
    config.pop('hk_board_lot_reductions');second=GlobalEquityEngine(config,market='hk')
    second._execute_bars(dates[:2],{'2840.HK':q.iloc[:2]},q[['close']].iloc[:2].rename(columns={'close':'2840.HK'}),weights.iloc[:2],['2840.HK'])
    left=[asdict(f) for f in first.fill_records if f.timestamp<pd.Timestamp('2025-06-30')]
    right=[asdict(f) for f in second.fill_records if f.timestamp<pd.Timestamp('2025-06-30') and f.reason!='end_of_backtest']
    assert left==right
