"""Behavior checks for the offline adaptation, not broker certification."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("baseline_under_test", Path(__file__).with_name("baseline.py"))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


class BaselineChecks(unittest.TestCase):
    def test_ema_sma_seed_and_update(self):
        values = list(range(1, 41))
        result = b.ema(values, 15)
        self.assertEqual(result[:14], [0.] * 14)
        self.assertEqual(result[14], 8.)
        self.assertEqual(result[15], 9.)
        self.assertEqual(result[-1], 33.)
        self.assertEqual(b.ema(values, 30)[29], 15.5)

    def test_tolerance_is_asymmetric(self):
        self.assertIsNone(b.ema_action({"ready": False, "fast": 200, "slow": 100}, 0))
        self.assertIsNone(b.ema_action({"ready": True, "fast": 100.01, "slow": 100}, 0))
        self.assertEqual(b.ema_action({"ready": True, "fast": 100.02, "slow": 100}, 0), 1)
        self.assertIsNone(b.ema_action({"ready": True, "fast": 101, "slow": 100}, 5))
        self.assertEqual(b.ema_action({"ready": True, "fast": 99.999, "slow": 100}, 5), 0)

    def test_future_prefix_causality_and_source_decisions(self):
        data = b.read(b.OLD / "data.json")
        days, _, _ = b.old.clocks(data)
        signals, formation = b.form(data, days)
        cutoff = "2019-12-31"
        truncated = {"prices": {s: {d: v for d, v in prices.items() if d <= cutoff} for s, prices in data["prices"].items()},
                     "dividends": {s: {d: v for d, v in div.items() if d <= cutoff} for s, div in data["dividends"].items()}}
        prefix_signals, prefix_formation = b.form(truncated, [d for d in days if d <= cutoff])
        self.assertEqual(prefix_signals, {d: v for d, v in signals.items() if d <= cutoff})
        self.assertEqual(prefix_formation, {d: v for d, v in formation.items() if d < cutoff})
        self.assertEqual(b.source_rule_check(signals)["source_on_data_state_checks"], 2 * len(days))

    def test_unsettled_cash_and_retry_after_expiry(self):
        days = ["2015-01-02", "2015-01-05", "2015-01-06", "2015-01-07"]
        all_days = ["2014-12-31"] + days
        data = {"prices": {"SPY": {d: {"open": "10", "close": "10", "volume": "100000"} for d in all_days}}, "dividends": {"SPY": {}}}
        bull = {"ready": True, "fast": 11, "slow": 10}
        bear = {"ready": True, "fast": 9, "slow": 10}
        signals = {"2014-12-31": bull, "2015-01-02": bear, "2015-01-05": bull, "2015-01-06": bull}
        settles = {d: "2015-01-06" for d in days}
        result = b.simulate("lean_ema15_30", 100, {"fee_bps": 30, "minimum_fee": 1, "slippage_bps": 0},
                            data, signals, {}, days, settles, {})
        self.assertEqual([r["positions"]["SPY"] for r in result["curve"]], [9, 0, 0, 9])
        self.assertEqual(result["orders"][2]["filled"], 0)
        self.assertGreater(result["orders"][2]["expired"], 0)
        b.verify_ledger(result, data, {"fee_bps": 30, "minimum_fee": 1, "slippage_bps": 0})

    def test_zero_volume_and_integer_shares(self):
        data = {"prices": {"SPY": {"2014-12-31": {"open": "10", "close": "10", "volume": "100000"},
                                   "2015-01-02": {"open": "10", "close": "10", "volume": "0"}}}, "dividends": {"SPY": {}}}
        result = b.simulate("lean_ema15_30", 105, {"fee_bps": 30, "minimum_fee": 1, "slippage_bps": 10}, data,
                            {"2014-12-31": {"ready": True, "fast": 11, "slow": 10}}, {}, ["2015-01-02"], {}, {})
        self.assertEqual(result["curve"][0]["positions"]["SPY"], 0)
        self.assertEqual(result["orders"][0]["desired"], 10)
        self.assertEqual(result["orders"][0]["filled"], 0)

    def test_sell_fee_from_proceeds_sensitivity(self):
        days = ["2015-01-02", "2015-01-05", "2015-01-06"]
        data = {"prices": {"SPY": {d: {"open": "100", "close": "100", "volume": "100000"} for d in ["2014-12-31"] + days}}, "dividends": {"SPY": {}}}
        signals = {"2014-12-31": {"ready": True, "fast": 11, "slow": 10},
                   "2015-01-02": {"ready": True, "fast": 9, "slow": 10},
                   "2015-01-05": {"ready": True, "fast": 9, "slow": 10}}
        costs = {"fee_bps": 100, "minimum_fee": 1, "slippage_bps": 0}
        args = ("lean_ema15_30", 1010, costs, data, signals, {}, days, {d: "2015-01-06" for d in days}, {})
        legacy = b.simulate(*args)
        sensitivity = b.simulate(*args, sell_fee_from_proceeds=True)
        self.assertEqual(legacy["curve"][1]["positions"]["SPY"], 10)
        self.assertEqual(sensitivity["curve"][1]["positions"]["SPY"], 0)
        self.assertEqual(sensitivity["curve"][1]["cash"], "0.00")
        self.assertEqual(sensitivity["curve"][1]["receivables"]["SPY:sale:2015-01-05"]["amount"], "990.00")
        self.assertEqual(sensitivity["curve"][2]["cash"], "990.00")
        b.verify_ledger(sensitivity, data, costs)


if __name__ == "__main__":
    unittest.main()
