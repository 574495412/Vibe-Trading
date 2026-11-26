"""Holding units differ across weekends, intraday bars and scale-ins."""
from dataclasses import replace
import pandas as pd
import pytest
from backtest.metrics import calc_metrics, win_rate_and_stats
from backtest.models import TradeRecord


def trade(start, end, bars):
    return TradeRecord(symbol='A.US', direction=1, entry_price=100., exit_price=101.,
        entry_time=pd.Timestamp(start), exit_time=pd.Timestamp(end), size=1., leverage=1.,
        pnl=1., pnl_pct=1., exit_reason='signal', holding_bars=bars, commission=0.)


@pytest.mark.parametrize('start,end,bars,days', [
    ('2026-01-02', '2026-01-05', 1., 3.),
    ('2026-01-02 10:00', '2026-01-02 14:00', 4., round(4/24,4)),
    ('2026-01-02', '2026-01-02', 0., 0.),
    # A compressed position's bar age may be weighted over scale-ins, while
    # TradeRecord.entry_time intentionally retains the first opening clock.
    ('2026-01-02', '2026-01-12', 3.5, 10.),
])
def test_native_metrics_keep_legacy_bars_and_separate_timestamp_duration(start,end,bars,days):
    t=trade(start,end,bars)
    equity=pd.Series([1000.,1001.],index=pd.date_range('2026-01-01',periods=2))
    metrics=calc_metrics(equity,[t],1000.)
    assert metrics['avg_holding_days']==metrics['avg_holding_bars']==bars
    assert metrics['avg_holding_calendar_days']==days
    assert metrics['holding_calendar_count']==1


def test_missing_and_negative_calendar_clocks_are_not_imputed_from_bars():
    valid=trade('2026-01-02','2026-01-05',1.)
    missing=replace(valid,entry_time=pd.NaT,holding_bars=100.)
    negative=replace(valid,exit_time=pd.Timestamp('2026-01-01'),holding_bars=100.)
    result=win_rate_and_stats([valid,missing,negative])
    assert result['avg_holding_bars']==67.
    assert result['avg_holding_calendar_days']==3.
    assert result['holding_calendar_count']==1
    unknown=win_rate_and_stats([missing,negative])
    assert unknown['avg_holding_calendar_days'] is None
    assert unknown['holding_calendar_count']==0


def test_empty_metrics_have_explicit_units():
    empty=calc_metrics(pd.Series(dtype=float),[],1000.)
    assert empty['avg_holding_days']==empty['avg_holding_bars']==0
    assert empty['avg_holding_calendar_days']==empty['holding_calendar_count']==0
