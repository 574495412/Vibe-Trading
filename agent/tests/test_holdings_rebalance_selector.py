"""Holdings-aware selection uses lagged signals and actual, funded positions."""

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine


class Loader:
    def __init__(self, frames):
        self.frames = frames

    def fetch(self, *args, **kwargs):
        return self.frames


def setup_case():
    dates = pd.bdate_range("2024-06-03", periods=4)
    frames = {
        symbol: pd.DataFrame({"open": price, "close": price}, index=dates)
        for symbol, price in {"A.US": 100.0, "B.US": 5000.0}.items()
    }
    config = {
        "codes": list(frames),
        "initial_cash": 1000,
        "position_adjustment": "rebalance",
        "us_whole_shares": True,
        "slippage_us": 0,
        "rebalance_mask": [str(dates[1].date()), str(dates[2].date())],
    }
    return dates, frames, config


def test_selector_gets_lagged_scores_and_funded_holdings(tmp_path):
    dates, frames, config = setup_case()
    calls = []

    class Signal:
        def generate(self, data):
            return {
                "A.US": pd.Series([0.5, 0.1, 0.0, 0.0], index=dates),
                "B.US": pd.Series([0.0, 0.8, 0.0, 0.0], index=dates),
            }

        def select_rebalance_targets(self, scores, held):
            calls.append((scores, held))
            return {"A.US": 0.5, "B.US": 0.5}

    GlobalEquityEngine(config).run_backtest(config, Loader(frames), Signal(), tmp_path)
    assert calls == [
        ({"A.US": 0.5, "B.US": 0.0}, frozenset()),
        ({"A.US": 0.1, "B.US": 0.8}, frozenset({"A.US"})),
    ]
    targets = pd.read_csv(tmp_path / "artifacts/target_positions.csv", index_col=0)
    assert targets["B.US"].tolist() == [0.0, 0.5, 0.5, 0.5]
    assert all(fill["symbol"] == "A.US" for fill in _fills(tmp_path))


def _fills(tmp_path):
    import json

    return [json.loads(line) for line in (tmp_path / "artifacts/fills.jsonl").read_text().splitlines()]


@pytest.mark.parametrize("selected", [{"UNKNOWN.US": 0.1}, {"A.US": 1.01}, {"A.US": float("nan")}])
def test_selector_rejects_invalid_target_weights(tmp_path, selected):
    dates, frames, config = setup_case()

    class Signal:
        def generate(self, data):
            return {symbol: pd.Series(0.0, index=dates) for symbol in data}

        def select_rebalance_targets(self, scores, held):
            return selected

    with pytest.raises(ValueError, match="returned invalid target weights"):
        GlobalEquityEngine(config).run_backtest(config, Loader(frames), Signal(), tmp_path)
