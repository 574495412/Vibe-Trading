"""Native feasibility filtering changes entries, without pricing future closes."""

import json
from pathlib import Path
import runpy

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine


def setup(enabled):
    dates = pd.bdate_range("2024-06-03", periods=4)
    frames = {s: pd.DataFrame({"open": p, "close": p, "volume": 1e8}, index=dates)
        for s, p in {"0001.HK": 1000., "0002.HK": 20., "0003.HK": 15., "0004.HK": 10.}.items()}
    cfg = {"codes": list(frames), "initial_cash": 100000, "position_adjustment": "rebalance",
        "hk_cash_account": True, "hk_require_explicit_lots": True,
        "hk_lot_sizes": dict.fromkeys(frames, 500), "hk_all_in_fee_bps": 50,
        "hk_minimum_fee": 15, "slippage_hk": .001, "entry_feasibility": enabled,
        "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2024-05-01", "2024-07-01")],
        "entry_feasibility_slot_weight": .8 / 3,
        "rebalance_mask": [str(dates[1].date())]}
    return dates, frames, cfg


class Signal:
    def generate(self, frames):
        return {s: pd.Series(v, index=frames[s].index)
            for s, v in zip(sorted(frames), [1., .8, .6, .4], strict=True)}

    def select_rebalance_targets_at(self, scores, held, timestamp):
        ranked = sorted((s for s, v in scores.items() if v > 0), key=lambda s: (-scores[s], s))
        return dict.fromkeys(ranked[:3], .8 / 3)


class Loader:
    def __init__(self, frames):
        self.frames = frames

    def fetch(self, *args, **kwargs):
        return self.frames


def test_unaffordable_name_does_not_consume_selected_slot_or_change_native_costs(tmp_path):
    for enabled in [False, True]:
        dates, frames, cfg = setup(enabled)
        out = tmp_path / str(enabled)
        engine = GlobalEquityEngine(cfg, market="hk")
        engine.run_backtest(cfg, Loader(frames), Signal(), out)
        targets = pd.read_csv(out / "artifacts/target_positions.csv", index_col=0)
        day = str(dates[1].date())
        selected = targets.loc[day][targets.loc[day] > 0].index.tolist()
        assert selected == (["0002.HK", "0003.HK", "0004.HK"] if enabled else ["0001.HK", "0002.HK", "0003.HK"])
        fills = [json.loads(x) for x in (out / "artifacts/fills.jsonl").read_text().splitlines()]
        opens = [f for f in fills if f["signed_quantity"] > 0]
        assert len(opens) == (3 if enabled else 2)
        assert all(f["signed_quantity"] % 500 == 0 and f["fee"] == pytest.approx(max(15, f["notional"] * .005)) for f in opens)
        assert sum(f["notional"] for f in opens) <= 80000
        assert (out / "artifacts/entry_feasibility.json").exists() == enabled


def test_current_close_is_not_used_for_entry_eligibility(tmp_path):
    rows = []
    for shock in [False, True]:
        dates, frames, cfg = setup(True)
        if shock:
            for frame in frames.values():
                frame.loc[dates[1]:, "close"] = 1e6
        out = tmp_path / str(shock)
        GlobalEquityEngine(cfg, market="hk").run_backtest(cfg, Loader(frames), Signal(), out)
        rows.append(json.loads((out / "artifacts/entry_feasibility.json").read_text()))
    assert rows[0] == rows[1]


def test_held_expensive_name_exempt_and_wrong_slot_weight_rejected():
    from backtest.models import Position

    dates, frames, cfg = setup(True)
    engine = GlobalEquityEngine(cfg, market="hk")
    engine.positions["0001.HK"] = Position(symbol="0001.HK", direction=1, size=500, entry_price=1000,
        entry_time=dates[0], leverage=1)
    engine.prepare_target_rebalance_session(dates[1], frames, list(frames), 100000,
        scheduled=True, stopped=False, terminal=False)
    scores = engine.prepare_rebalance_scores(dict.fromkeys(frames, 1.), dates[1])
    assert scores["0001.HK"] == 1
    assert engine._entry_feasibility_journal[0]["held_exempt"]
    with pytest.raises(ValueError, match="fixed slot"):
        engine.validate_rebalance_selection({"0001.HK": .4}, dates[1])


@pytest.mark.parametrize("override", [
    {"entry_feasibility": 1}, {"entry_feasibility_slot_weight": 0},
    {"entry_feasibility_slot_weight": float("nan")}, {"entry_feasibility_slot_weight": True},
    {"entry_feasibility_slot_weight": None}, {"hk_require_explicit_lots": False},
    {"hk_cash_account": False}, {"interval": "1h"}, {"position_adjustment": "hold"},
])
def test_invalid_contract_rejected(override):
    _, _, cfg = setup(True)
    with pytest.raises(ValueError):
        GlobalEquityEngine({**cfg, **override}, market="hk")


def test_candidate_source_preserves_eligible_incumbent_when_fewer_slots_feasible():
    root = Path(__file__).resolve().parents[2]
    p = root / "agent/research/crypto_equity_feasibility_20261110_v11/build_signal.py"
    build = runpy.run_path(str(p))["build_signal"]
    parent = '''TOP_K = 3
N_DROP = 1
BUDGET = .8
ALLOCATION = 'equal'
class SignalEngine:
    def select_rebalance_targets(self,scores,held):
        ranked = sorted((s for s,v in scores.items() if v>0),key=lambda s:(-scores[s],s))
        if len(ranked) < TOP_K:
            return {}
        incumbents = [s for s in ranked if s in held][:TOP_K]
        protected = set(incumbents[:max(0,len(incumbents)-N_DROP)])
        selected = protected.union([s for s in ranked if s not in protected][:TOP_K-len(protected)])
        return dict.fromkeys(selected,.8/TOP_K)
'''
    for enabled in [False, True]:
        namespace = {}
        exec(build(parent, enabled), namespace)
        targets = namespace["SignalEngine"]().select_rebalance_targets({"held": .8, "blocked": 0}, {"held"})
        assert targets == ({"held": .8 / 3} if enabled else {})
    assert build(parent, False) == parent


def test_selector_cannot_reintroduce_blocked_entry():
    dates, frames, cfg = setup(True)
    engine = GlobalEquityEngine(cfg, market="hk")
    engine.prepare_target_rebalance_session(dates[1], frames, list(frames), 100000,
        scheduled=True, stopped=False, terminal=False)
    assert engine.prepare_rebalance_scores(dict.fromkeys(frames, 1.), dates[1])["0001.HK"] == 0
    with pytest.raises(ValueError, match="feasibility"):
        engine.validate_rebalance_selection({"0001.HK": .8/3}, dates[1])


def test_enabled_policy_requires_native_holdings_selector(tmp_path):
    _, frames, cfg = setup(True)

    class NoSelector:
        generate = Signal.generate

    with pytest.raises(ValueError, match="actual-holdings"):
        GlobalEquityEngine(cfg, market="hk").run_backtest(cfg, Loader(frames), NoSelector(), tmp_path)


def test_scoped_stock_filter_keeps_different_gold_weight_and_native_fills(tmp_path):
    journals = []
    for shock in [False, True]:
        dates, frames, cfg = setup(True)
        stocks = list(frames)
        frames['2840.HK'] = pd.DataFrame({'open': 200., 'close': 200., 'volume': 1e8}, index=dates)
        cfg.update(codes=list(frames), entry_feasibility_symbols=stocks,
                   entry_feasibility_slot_weight=.4/3)
        cfg['hk_lot_sizes']['2840.HK'] = 5
        if shock:
            for frame in frames.values():
                frame.loc[dates[1]:, 'close'] = 1e6

        class MixedSignal:
            def generate(self, data):
                return {s: pd.Series(v, index=data[s].index)
                        for s, v in zip([*stocks, '2840.HK'], [1., .8, .6, .4, .9], strict=True)}

            def select_rebalance_targets_at(self, scores, held, timestamp):
                eligible = sorted((s for s in stocks if scores[s] > 0), key=lambda s: -scores[s])
                return {**dict.fromkeys(eligible[:3], .4/3), '2840.HK': .4}

        out = tmp_path / str(shock)
        engine = GlobalEquityEngine(cfg, market='hk')
        engine.run_backtest(cfg, Loader(frames), MixedSignal(), out)
        targets = pd.read_csv(out/'artifacts/target_positions.csv', index_col=0)
        assert targets.loc[str(dates[1].date()), '2840.HK'] == .4
        assert targets.loc[str(dates[1].date()), '0001.HK'] == 0
        fills = [json.loads(x) for x in (out/'artifacts/fills.jsonl').read_text().splitlines()]
        opens = [f for f in fills if f['signed_quantity'] > 0]
        assert {f['symbol'] for f in opens} == {'0002.HK', '0003.HK', '0004.HK', '2840.HK'}
        assert all(f['fee'] == pytest.approx(max(15, f['notional']*.005)) for f in opens)
        journal = json.loads((out/'artifacts/entry_feasibility.json').read_text())
        assert {j['symbol'] for j in journal} == set(stocks)
        journals.append(journal)
        with pytest.raises(ValueError, match='fixed slot'):
            engine.validate_rebalance_selection({'0002.HK': .4}, dates[1])
    assert journals[0] == journals[1]


@pytest.mark.parametrize('scope', [[], ['0001.HK', '0001.HK'], '0001.HK',
                                   [None], ['1.HK'], [' 0001.HK'], ['0001.US']])
def test_invalid_entry_scope_rejected(scope):
    _, _, cfg = setup(True)
    with pytest.raises(ValueError, match='entry_feasibility_symbols'):
        GlobalEquityEngine({**cfg, 'entry_feasibility_symbols': scope}, market='hk')


def test_unknown_entry_scope_and_scope_without_enable_rejected():
    dates, frames, cfg = setup(True)
    cfg['entry_feasibility_symbols'] = ['9999.HK']
    engine = GlobalEquityEngine(cfg, market='hk')
    with pytest.raises(ValueError, match='missing from native data'):
        engine.prepare_target_rebalance_session(dates[1], frames, list(frames), 100000,
            scheduled=True, stopped=False, terminal=False)
    with pytest.raises(ValueError, match='entry_feasibility_symbols'):
        GlobalEquityEngine({**cfg, 'entry_feasibility': False}, market='hk')
