"""Entry-quality admission keeps actual incumbents and never fills missing slots."""

import importlib.util
from pathlib import Path

import pytest
import numpy as np
import pandas as pd

PATH = Path(__file__).parents[1] / "research/crypto_equity_entry_quality_20261110_v8/admission.py"
SPEC = importlib.util.spec_from_file_location("quality_admission", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_boundary_missing_and_old_holdings_are_entry_only_not_forced_exits():
    scores = {"A": .6, "B": .4, "C": .9, "D": .8, "E": .7}
    quality = {"A": float("nan"), "B": 10, "C": 24.999999, "D": 25, "E": float("nan")}
    selected = MODULE.quality_targets(scores, {"A", "B"}, quality, 3, .8)
    assert set(selected) == {"A", "B", "D"}
    assert selected == dict.fromkeys(selected, .8 / 3)


def test_one_replacement_limit_uses_actual_holdings_and_deterministic_ties():
    scores = {"A": .2, "B": .3, "C": .4, "D": .9, "E": .9}
    selected = MODULE.quality_targets(scores, {"A", "B", "C"}, dict.fromkeys(scores, 30), 3, .8)
    assert set(selected) == {"B", "C", "D"}
    assert len({"A", "B", "C"} - selected.keys()) == 1


def test_fewer_qualified_names_leave_cash_without_upsizing_or_liquidation():
    scores = {"A": .2, "B": .9, "C": .8}
    selected = MODULE.quality_targets(scores, {"A"}, {"A": 5, "B": 25, "C": 24}, 3, .8)
    assert selected == {"A": .8 / 3, "B": .8 / 3}
    assert sum(selected.values()) == pytest.approx(.8 * 2 / 3)
    assert MODULE.quality_targets(scores, set(), dict.fromkeys(scores, float("nan")), 3, .8) == {}


def test_old_alpha_ineligibility_still_excludes_holdings():
    selected = MODULE.quality_targets({"A": 0, "B": 1}, {"A"}, {"A": 100, "B": 30}, 3, .8)
    assert selected == {"B": .8 / 3}


@pytest.mark.parametrize("market", ["us", "hk"])
def test_concrete_signal_uses_previous_close_quality_and_has_causal_prefix(market):
    path = PATH.parent / (market + "_signal.py")
    spec = importlib.util.spec_from_file_location("entry_quality_" + market, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ENTRY_QUALITY == "off"
    module.ENTRY_QUALITY = "on"
    dates = pd.bdate_range("2024-01-02", periods=50)
    frames = {}
    for i in range(12):
        f = pd.DataFrame({"entry_adx14": 20.0, "score_MOM": 1 - i / 20,
            "score_HIGH": 1.0, "eligible": 1, "riskadj_score": 1 - i / 20,
            "core_member": 1, "active": 1}, index=dates)
        f.loc[dates[30]:, "entry_adx14"] = 30
        frames[str(i).zfill(2)] = f
    engine = module.SignalEngine()
    series = engine.generate(frames)
    scores = {s: v.loc[dates[29]] for s, v in series.items()}
    assert engine.select_rebalance_targets_at(scores, frozenset(), dates[30]) == {}
    assert engine.select_rebalance_targets_at(scores, frozenset({"00"}), dates[30]) == {"00": (1 if market == "us" else .8) / module.TOP_K}
    assert len(engine.select_rebalance_targets_at(scores, frozenset(), dates[31])) == module.TOP_K
    shorter = module.SignalEngine()
    short = shorter.generate({s: f.iloc[:35] for s, f in frames.items()})
    for s in series:
        pd.testing.assert_series_equal(short[s], series[s].iloc[:35])
        frames[s].loc[dates[35]:, "entry_adx14"] = np.nan
        frames[s].loc[dates[35]:, ["score_MOM", "riskadj_score"]] *= -1
    changed = module.SignalEngine()
    changed.generate(frames)
    assert changed.select_rebalance_targets_at(scores, frozenset(), dates[31]) == engine.select_rebalance_targets_at(scores, frozenset(), dates[31])


@pytest.mark.parametrize("market", ["us", "hk"])
def test_missing_previous_venue_session_cannot_reuse_a_stale_quality_observation(market):
    spec = importlib.util.spec_from_file_location("missing_quality_" + market, PATH.parent / (market + "_signal.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ENTRY_QUALITY == "off"
    module.ENTRY_QUALITY = "on"
    dates = pd.bdate_range("2024-01-02", periods=50)
    frames = {}
    for i in range(12):
        frames[str(i).zfill(2)] = pd.DataFrame({"entry_adx14": 30. if i == 0 else 20.,
            "score_MOM": 1., "score_HIGH": 1., "eligible": 1, "riskadj_score": 1.,
            "core_member": 1, "active": 1}, index=dates)
    frames["00"] = frames["00"].drop(index=dates[29])
    engine = module.SignalEngine()
    generated = engine.generate(frames)
    scores = {s: v.loc[dates[28]] for s, v in generated.items()}
    assert pd.isna(engine._entry_quality["00"].loc[dates[30]])
    assert engine.select_rebalance_targets_at(scores, frozenset(), dates[30]) == {}
