"""Native reused-factor contract, actual generated switches and entry-only clocks."""

import importlib.util
from pathlib import Path
import types

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry

HERE = Path(__file__).parents[1] / "research/crypto_equity_liquidity_20261110_v9"
SPEC = importlib.util.spec_from_file_location("liquidity_helpers", HERE / "liquidity.py")
HELPER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HELPER)


def test_turnover_is_a_nominal_price_volume_proxy_and_reuses_native_factor():
    dates = pd.bdate_range("2024-01-02", periods=40)
    frame = pd.DataFrame({"high": 12., "low": 9., "close": 9., "volume": 100.}, index=dates)
    proxy = HELPER.proxy_amount(frame)
    assert proxy.eq(1000.).all()
    panel = {"close": frame[["close"]].rename(columns={"close": "A"}), "amount": proxy.to_frame("A")}
    result = Registry().compute("gtja191_132", panel)
    assert result.iloc[:19].isna().all().all() and result.iloc[19:].eq(1000).all().all()
    split = frame.copy()
    split.loc[dates[20]:, ["high", "low", "close"]] /= 2
    split.loc[dates[20]:, "volume"] *= 2
    pd.testing.assert_series_equal(HELPER.proxy_amount(split), proxy)


def test_unknown_or_zero_volume_cannot_become_known_liquidity_and_requires_20_new_sessions():
    dates = pd.bdate_range("2024-01-02", periods=70)
    frame = pd.DataFrame({"high": 12., "low": 9., "close": 9., "volume": 100.}, index=dates)
    frame.loc[dates[30], "volume"] = 0
    proxy = HELPER.proxy_amount(frame)
    assert pd.isna(proxy.iloc[30])
    result = Registry().compute("gtja191_132", {"close": frame.close.to_frame("A"), "amount": proxy.to_frame("A")})
    assert result.iloc[30:50].isna().all().all() and result.iloc[50].eq(1000).all()
    frame.loc[dates[30], "volume"] = -1
    with pytest.raises(ValueError, match="Negative"):
        HELPER.proxy_amount(frame)


def test_entry_only_top5_keeps_old_holdings_and_at_most_one_elective_replacement():
    scores = {str(i): (10 - i) / 10 for i in range(10)}
    scores["5"] = .95
    liquidity = {str(i): float(i + 1) for i in range(10)}
    selected = HELPER.liquidity_targets(scores, {"0", "1", "2"}, liquidity)
    assert set(selected) == {"0", "1", "5"}
    assert len({"0", "1", "2"} - selected.keys()) == 1
    assert sum(selected.values()) == pytest.approx(.8)
    selected = HELPER.liquidity_targets(scores, {"0", "1"}, dict.fromkeys(scores, np.nan))
    assert selected == {"0": .8 / 3, "1": .8 / 3}


def test_ties_are_deterministic_and_missing_observations_do_not_take_liquidity_slots():
    scores = {str(i): .9 for i in range(8)}
    liquidity = {str(i): 100. for i in range(8)}
    liquidity["0"] = np.nan
    selected = HELPER.liquidity_targets(scores, set(), liquidity)
    assert set(selected) == {"1", "2", "3"}


@pytest.mark.parametrize("policy", ["off", "on"])
def test_concrete_generated_case_declares_default_and_uses_previous_union_session(policy):
    code = (HERE / "hk_signal.py").read_text()
    assert code.count('LIQUIDITY_FILTER = "off"') == 1
    module = types.ModuleType("generated_liquidity_case")
    exec(compile(code.replace('LIQUIDITY_FILTER = "off"', f"LIQUIDITY_FILTER = {policy!r}"), "<test>", "exec"), module.__dict__)
    assert module.LIQUIDITY_FILTER == policy
    dates = pd.bdate_range("2024-01-02", periods=50)
    frames = {str(i): pd.DataFrame({"entry_turnover20": float(10 - i), "riskadj_score": .9,
        "core_member": 1, "active": 1}, index=dates) for i in range(10)}
    frames["0"] = frames["0"].drop(index=dates[29])
    signal = module.SignalEngine()
    generated = signal.generate(frames)
    assert pd.isna(signal._liquidity["0"].loc[dates[30]])
    scores = {s: values.loc[dates[28]] for s, values in generated.items()}
    selected = signal.select_rebalance_targets_at(scores, frozenset(), dates[30])
    assert set(selected) == ({"0", "1", "2"} if policy == "off" else {"1", "2", "3"})
    shorter = module.SignalEngine()
    shorter.generate({s: f.loc[:dates[34]] for s, f in frames.items()})
    assert shorter.select_rebalance_targets_at(scores, frozenset(), dates[30]) == selected
    for frame in frames.values():
        frame.loc[dates[35]:, "entry_turnover20"] *= -1
    changed = module.SignalEngine()
    changed.generate(frames)
    assert changed.select_rebalance_targets_at(scores, frozenset(), dates[30]) == selected
