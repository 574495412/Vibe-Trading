"""Exercise exact generated source, lag clock, missing slots and held exemptions."""

from pathlib import Path
import runpy

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1] / "research/crypto_equity_direction_20261110_v12"
BUILD = runpy.run_path(str(HERE / "build_signal.py"))["build_signal"]
PARENT = '''ENTRY_QUALITY = 'off'
import math
import pandas as pd
TOP_K=3
class SignalEngine:
    def generate(self,data_map):
        quality = pd.DataFrame({s: f.entry_adx14 for s, f in data_map.items()})
        self._entry_quality = {s: quality[s].shift(1) for s in quality}
        return {s:f.score for s,f in data_map.items()}
    def select_rebalance_targets_at(self,scores,held,timestamp):
        if ENTRY_QUALITY == "off":
            return self.select_rebalance_targets(scores,held)
        quality = {s: values.loc[timestamp] for s, values in self._entry_quality.items()}
        return quality_targets(scores, held, quality, TOP_K, 0.8)
    def select_rebalance_targets(self,scores,held):
        return dict.fromkeys(sorted(scores,key=lambda s:-scores[s])[:TOP_K],.8/TOP_K)
'''


@pytest.mark.parametrize("method", ["direction", "joint"])
def test_exact_generated_default_uses_prior_session_not_decision_close(method):
    namespace = {}
    exec(BUILD(PARENT, method), namespace)
    assert namespace["ENTRY_QUALITY"] == method
    signal = namespace["SignalEngine"]()
    dates = pd.bdate_range("2024-01-02", periods=3)
    frames = {s: pd.DataFrame({"score": v, "entry_adx14": [26., 1., 1.],
        "entry_direction14": [d, -100., -100.]}, index=dates)
        for s, v, d in [("A", 1., 1.), ("B", .8, -1.), ("C", .6, 2.)]}
    signal.generate(frames)
    result = signal.select_rebalance_targets_at({"A":1.,"B":.8,"C":.6}, frozenset(), dates[1])
    assert result == {"A": .8/3, "C": .8/3}
    assert signal.select_rebalance_targets_at({"A":1.,"B":.8,"C":.6}, frozenset(), dates[2]) == {}


@pytest.mark.parametrize("method,expected", [("direction", {"A", "B"}), ("joint", {"B"})])
def test_direction_is_distinct_from_strength_and_eligible_held_name_is_exempt(method, expected):
    namespace = {}
    exec(BUILD(PARENT, method), namespace)
    fn = namespace["directional_targets"]
    result = fn({"A":1.,"B":.8,"C":.6}, {"B"}, {"A":1.,"B":-1.,"C":-1.},
        {"A":20.,"B":float("nan"),"C":50.}, method, 3, .8)
    assert set(result) == expected
    assert all(w == .8/3 for w in result.values())


def test_at_most_one_elective_replacement_and_missing_direction_not_admitted():
    namespace = {}
    exec(BUILD(PARENT, "direction"), namespace)
    fn = namespace["directional_targets"]
    result = fn({"A":1.,"B":.9,"C":.8,"D":.7,"E":.6}, {"C","D","E"},
        dict.fromkeys(["A","B","C","D","E"],1.), {}, "direction",3,.8)
    assert set(result) == {"A","C","D"}
    assert fn({"A":1.}, set(), {}, {}, "direction",3,.8) == {}
    assert BUILD(PARENT,"off") == PARENT


def test_generator_rejects_missing_default_instead_of_manual_test_override():
    with pytest.raises(ValueError, match="default"):
        BUILD(PARENT.replace("ENTRY_QUALITY = 'off'", ""), "direction")
