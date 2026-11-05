"""Compare the separate research engine with the frozen 28-day reference."""

import copy
import importlib.util
import math
from pathlib import Path

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[2] / 'research/core_factor_evidence_20261104'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def modules_and_data():
    reference = load('spot_replay')
    dual = load('spot_dual_exploration')
    # The unit contract must run in a clean checkout without redistributing
    # downloaded exchange candles. Alternate rising/falling regimes and gaps
    # exercise cash allocation, timing and both symbols on a fixed daily grid.
    data = {}
    dates = pd.date_range('2019-09-01', reference.END, freq='D')
    for j, symbol in enumerate(dual.SYMBOLS):
        rows = {}
        for n, day in enumerate(dates):
            price = (100 + 50*j) * math.exp(.0002*n + .12*math.sin(n/(17+7*j)))
            rows[day.date().isoformat()] = {
                'open': price * (1 + .004*math.cos(n/3+j)),
                'close': price, 'volume': 1000000 + 10000*math.sin(n/5+j),
            }
        data[symbol] = rows
    return reference, dual, data


def test_historical_engine_parity_when_local_market_capture_is_available():
    if not list((ROOT / 'raw').glob('BTCUSDT_*.json')):
        pytest.skip('Optional historical capture is not distributed with source')
    reference, dual = load('spot_replay'), load('spot_dual_exploration')
    data, _ = reference.load()
    args = dict(fee=.002, slip=.0006, delay=1, weekday=2)
    assert dual.replay(data, '2025-01-01', scores=dual.factor_scores(data, dual.single_factor), **args) == reference.replay(data, '2025-01-01', **args)


@pytest.mark.parametrize('start', ['2020-01-01', '2025-01-01'])
@pytest.mark.parametrize('fee,slip,delay', [(0.001, 0.0003, 0), (0.002, 0.0006, 1)])
@pytest.mark.parametrize('weekday', [0, 2, 3])
def test_research_engine_matches_frozen_28_day_reference(modules_and_data, start, fee, slip, delay, weekday):
    reference, dual, data = modules_and_data
    args = dict(fee=fee, slip=slip, delay=delay, weekday=weekday)
    scores = dual.factor_scores(data, dual.single_factor)
    actual = dual.replay(data, start, scores=scores, **args)
    expected = reference.replay(data, start, **args)
    assert actual == expected


def test_future_perturbation_cannot_change_prior_scores_or_replay(modules_and_data):
    _, dual, data = modules_and_data
    changed = copy.deepcopy(data)
    cutoff = '2026-05-01'
    for symbol in dual.SYMBOLS:
        for day, row in changed[symbol].items():
            if day >= cutoff:
                row['close'] *= 1.7
                row['open'] *= 1.7
                row['volume'] *= 2
    scores, changed_scores = dual.factor_scores(data), dual.factor_scores(changed)
    pd.testing.assert_frame_equal(scores.loc[:'2026-04-30'], changed_scores.loc[:'2026-04-30'])
    args = dict(fee=0.002, slip=0.0006, delay=1, weekday=0)
    _, original_nav, original_trades = dual.replay(data, '2025-01-01', scores=scores, **args)
    _, changed_nav, changed_trades = dual.replay(changed, '2025-01-01', scores=changed_scores, **args)
    assert [x for x in original_nav if x['date'] < cutoff] == [x for x in changed_nav if x['date'] < cutoff]
    assert [x for x in original_trades if x['date'] < cutoff] == [x for x in changed_trades if x['date'] < cutoff]


def test_official_dual_score_requires_85_complete_daily_closes(modules_and_data):
    _, dual, data = modules_and_data
    scores = dual.factor_scores(data)
    for symbol in dual.SYMBOLS:
        day = '2020-01-01'
        price = data[symbol][day]['close']
        expected = min(price / data[symbol]['2019-12-04']['close'] - 1,
                       price / data[symbol]['2019-10-09']['close'] - 1)
        assert scores.loc[pd.Timestamp(day, tz='UTC'), symbol] == pytest.approx(expected)
