from pathlib import Path
import importlib.util

import numpy as np
import pandas as pd


spec = importlib.util.spec_from_file_location("correlation_strategy", Path(__file__).with_name("signal_engine.py"))
signal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signal)


def test_correlations_use_the_current_execution_key(monkeypatch):
    monkeypatch.setattr(signal, "CAP_ENABLED", True)
    monkeypatch.setattr(signal, "TOP_K", 3)
    selector = signal.SignalEngine()
    selector.symbol_index = dict(zip("ABCD", range(4), strict=True))
    conflict = np.zeros((4, 4), dtype=bool)
    conflict[0, 1] = conflict[1, 0] = True
    selector.blocked = {"2025-01-02": conflict, "2025-02-03": np.zeros((4,4),dtype=bool)}
    scores = dict(A=4., B=3., C=2., D=1.)
    held = frozenset("ABC")
    one = selector.select_rebalance_targets_at(scores, held, pd.Timestamp("2025-01-02"))
    two = selector.select_rebalance_targets_at(scores, held, pd.Timestamp("2025-02-03"))
    assert set(one) == set("ACD") and set(two) == set("ABC")


def test_capacity_shortfall_keeps_cash(monkeypatch):
    monkeypatch.setattr(signal, "CAP_ENABLED", True)
    monkeypatch.setattr(signal, "TOP_K", 3)
    monkeypatch.setattr(signal, "BUDGET", .8)
    selector = signal.SignalEngine()
    selector.symbol_index = dict(zip("ABCD", range(4), strict=True))
    selector.blocked = {"2025-01-02": ~np.eye(4,dtype=bool)}
    weights = selector.select_rebalance_targets_at(dict(A=4., B=3., C=2., D=1.),
                                                  frozenset("AB"),pd.Timestamp("2025-01-02"))
    assert weights == {"A": .8/3}
