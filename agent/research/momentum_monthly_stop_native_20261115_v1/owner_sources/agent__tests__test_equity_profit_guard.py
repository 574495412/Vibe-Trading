"""Native close observations, next-open exits, campaign cash costs and guards."""

from dataclasses import asdict

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine


def case(**overrides):
    dates = pd.bdate_range("2021-03-01", periods=8)
    cfg = {"initial_cash": 1000, "us_cash_account": True, "us_whole_shares": True,
        "position_adjustment": "rebalance", "interval": "1D", "slippage_us": 0,
        "equity_profit_guard": True, "rebalance_mask": [str(dates[i].date()) for i in [0, 3, 5]],
        "us_settlement_dates": [str(d.date()) for d in pd.bdate_range("2021-02-01", "2021-05-01")]}
    cfg.update(overrides)
    frame = pd.DataFrame({"open": [100, 102, 104, 90, 100, 100, 100, 100],
        "close": [102, 104, 102, 120, 100, 100, 100, 100], "high": 130,
        "low": 80, "volume": 100000}, index=dates)
    return dates, cfg, {"A.US": frame}, pd.DataFrame({"A.US": 1.0}, index=dates)


def run(dates, cfg, frames, targets):
    e = GlobalEquityEngine(cfg, market="hk" if cfg.get("hk_cash_account") else "us")
    e._execute_bars(dates, frames, pd.DataFrame({s: f.close for s, f in frames.items()}),
        targets, list(frames), rebalance_selector=lambda scores, held: {s: v for s, v in scores.items() if v > 0})
    return e


def test_close_observed_fixed_allowance_next_open_and_gap_are_not_guaranteed_profit():
    dates, cfg, frames, targets = case()
    cfg["rebalance_mask"] = [str(dates[i].date()) for i in [0, 3, 6]]
    e = run(dates, cfg, frames, targets)
    observations = [r for r in e._profit_guard_journal if r["event"] == "observe"]
    assert [(r["net_liquidation_pnl"], r["peak"], r["allowance"], r["pending"])
            for r in observations[:3]] == [(20, 20, 10, False), (40, 40, 10, False), (20, 40, 10, True)]
    exit_fill = next(f for f in e.fill_records if f.reason == "profit_guard")
    assert exit_fill.timestamp == dates[3] and exit_fill.execution_price == 90
    assert e.trades[0].pnl == -100  # actual gap open, not yesterday's threshold
    entries = [f.timestamp for f in e.fill_records if f.action == "open"]
    assert entries == [dates[0], dates[6]]  # later scheduled selection, after settlement


def test_default_off_preserves_all_financial_evidence_and_emits_no_guard_events():
    dates, cfg, frames, targets = case(equity_profit_guard=False)
    off = run(dates, cfg, frames, targets)
    cfg.pop("equity_profit_guard")
    default = run(dates, cfg, frames, targets)
    assert not default._profit_guard_journal and not off._profit_guard_journal
    assert [asdict(f) for f in off.fill_records] == [asdict(f) for f in default.fill_records]
    assert off.capital == default.capital and off._cash_journal == default._cash_journal
    assert all(f.reason != "profit_guard" for f in off.fill_records)


def test_partial_reductions_increases_and_remaining_fees_share_one_campaign():
    dates, cfg, frames, targets = case(us_commission=0.01, us_minimum_fee=1)
    cfg["rebalance_mask"] = [str(dates[i].date()) for i in [0, 1, 2]]
    targets["A.US"] = [0.4, 0.8, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2]
    frames["A.US"]["open"] = [100, 102, 104, 104, 104, 104, 104, 104]
    frames["A.US"]["close"] = [101, 104, 106, 106, 106, 106, 106, 106]
    e = run(dates, cfg, frames, targets)
    r = next(r for r in e._profit_guard_journal if r["event"] == "observe" and r["date"] == str(dates[2].date()))
    actual = [t for t in e.trades if t.exit_time == dates[2]]
    assert len(actual) == 1 and r["realized_net_pnl"] == pytest.approx(actual[0].pnl - actual[0].commission)
    assert r["initial_notional"] == 400 and r["entry_time"] == dates[0].isoformat()
    assert r["net_liquidation_pnl"] == pytest.approx(r["realized_net_pnl"]
        + r["quantity"] * (106 - r["entry_price"]) - r["remaining_entry_fee"] - r["exit_fee"])
    assert any(f.action == "increase" for f in e.fill_records)


def test_open_and_exit_costs_can_prevent_arming_on_small_gross_profit():
    dates, cfg, frames, targets = case(us_commission=0.01)
    frames["A.US"].loc[:, "open"] = 100
    frames["A.US"].loc[:, "close"] = 101
    e = run(dates, cfg, frames, targets)
    assert all(not r["armed"] for r in e._profit_guard_journal if r["event"] == "observe")
    assert not any(f.reason == "profit_guard" for f in e.fill_records)


def test_future_price_changes_do_not_change_prior_fills_or_observations():
    dates, cfg, frames, targets = case()
    original = run(dates, cfg, frames, targets)
    frames["A.US"].loc[dates[4]:, ["open", "close"]] *= 7
    changed = run(dates, cfg, frames, targets)
    assert [asdict(f) for f in original.fill_records if f.timestamp < dates[4]] == [
        asdict(f) for f in changed.fill_records if f.timestamp < dates[4]]
    assert [r for r in original._profit_guard_journal if r["date"] < str(dates[4].date())] == [
        r for r in changed._profit_guard_journal if r["date"] < str(dates[4].date())]


def test_corporate_action_runs_first_and_cancels_pre_action_exit_intent():
    dates, cfg, frames, targets = case(us_corporate_actions=[{"symbol": "A.US", "date": "2021-03-04",
        "kind": "split", "ratio": 2, "source": "fixture"}])
    frames["A.US"].loc[dates[3]:, ["open", "close", "high", "low"]] /= 2
    e = run(dates, cfg, frames, targets)
    assert any(r.get("reason") == "corporate_action" for r in e._profit_guard_journal)
    assert not any(f.reason == "profit_guard" and f.timestamp == dates[3] for f in e.fill_records)
    cfg["us_corporate_actions"][0] = {"symbol": "A.US", "date": "2021-03-04", "kind": "unsupported", "source": "fixture"}
    with pytest.raises(ValueError, match="UNRESOLVED_MATERIAL_ACTION"):
        run(dates, cfg, frames, targets)


@pytest.mark.parametrize("volume", [0, float("nan"), 100])
def test_native_capacity_rejects_unexecutable_guard_exit(volume):
    dates, cfg, frames, targets = case(equity_max_previous_volume_fraction=0.001)
    prev = frames["A.US"].iloc[:1].copy()
    prev.index = [dates[0] - pd.offsets.BDay()]
    frames["A.US"] = pd.concat([prev, frames["A.US"]])
    frames["A.US"].loc[dates[2], "volume"] = volume
    with pytest.raises(ValueError, match="UNKNOWN_CAPACITY"):
        run(dates, cfg, frames, targets)


def test_guard_sale_proceeds_remain_locked_and_other_buy_intents_stay_bounded():
    dates, cfg, frames, targets = case(cash_rebalance_retry_sessions=5)
    frames["B.US"] = frames["A.US"].copy()
    frames["B.US"].loc[:, ["open", "close"]] = 100
    targets["B.US"] = 0.0
    targets.loc[dates[3]:, "B.US"] = 1.0
    targets.loc[dates[3]:, "A.US"] = 0.0
    cfg["rebalance_mask"] = [str(dates[i].date()) for i in [0, 3]]
    e = run(dates, cfg, frames, targets)
    buys = [f for f in e.fill_records if f.symbol == "B.US" and f.action == "open"]
    assert buys and buys[0].timestamp > dates[3]
    assert all(r["available_cash"] >= -1e-8 for r in e._cash_journal)


@pytest.mark.parametrize("value", [1, None, "true"])
def test_nonboolean_guard_rejected(value):
    _, cfg, _, _ = case(equity_profit_guard=value)
    with pytest.raises(ValueError, match="boolean"):
        GlobalEquityEngine(cfg)


@pytest.mark.parametrize("change", [{"interval": "1h"}, {"rebalance_mask": None},
    {"position_adjustment": "hold"}, {"us_cash_account": False}])
def test_unsupported_execution_contract_rejected(change):
    _, cfg, _, _ = case(**change)
    with pytest.raises(ValueError):
        GlobalEquityEngine(cfg)


def test_hk_partial_capacity_retains_pending_exit_and_never_rebuys_at_exit_open():
    dates, cfg, frames, targets = case()
    cfg.pop("us_cash_account")
    cfg.pop("us_whole_shares")
    calendar = cfg.pop("us_settlement_dates")
    cfg.update(hk_cash_account=True, hk_settlement_dates=calendar,
        hk_lot_sizes={"A.HK": 5}, hk_require_explicit_lots=True, hk_all_in_fee_bps=0,
        slippage_hk=0, equity_max_previous_volume_fraction=0.001, hk_capacity_execution="partial")
    frame = frames["A.US"].copy()
    previous = frame.iloc[:1].copy()
    previous.index = [dates[0] - pd.offsets.BDay()]
    frame = pd.concat([previous, frame])
    frame.loc[dates[2], "volume"] = 5000
    e = run(dates, cfg, {"A.HK": frame}, targets.rename(columns={"A.US": "A.HK"}))
    executions = [r for r in e._profit_guard_journal if r["event"] == "execute"]
    assert [(r["date"], r["remaining_quantity"]) for r in executions[:2]] == [
        (str(dates[3].date()), 5), (str(dates[4].date()), 0)]
    assert not any(f.timestamp in {dates[3], dates[4]} and f.signed_quantity > 0 for f in e.fill_records)
    assert all(abs(f.signed_quantity) % 5 == 0 for f in e.fill_records)


def test_guard_cancels_only_the_stopped_symbols_cash_retry_intent():
    dates, cfg, frames, targets = case(cash_rebalance_retry_sessions=5)
    e = GlobalEquityEngine(cfg)
    # Native methods create the position and its close observation. Seed only
    # the retry state to isolate cancellation from unrelated settlement timing.
    e._bar_idx = 0
    e._bar_ts = dates[0]
    e.before_rebalance_bar(dates[0], frames, list(frames))
    e._execute_target_rebalance({"A.US": 1}, frames, dates[0], 1000, list(frames))
    e.after_rebalance_bar(dates[0], frames, list(frames))
    state = e._profit_guard_state["A.US"]
    state["pending"] = True
    e._cash_retry_pending = {"A.US": {"id": 1, "remaining": 2}, "B.US": {"id": 2, "remaining": 3}}
    e._bar_idx = 1
    e._bar_ts = dates[1]
    e.before_rebalance_bar(dates[1], frames, list(frames))
    assert set(e._cash_retry_pending) == {"B.US"}
    assert e._cash_retry_journal[-1]["reason"] == "profit_guard"


@pytest.mark.parametrize("kind", ["missing_selector", "target_panel", "ignores_exclusion"])
def test_run_workflow_rejects_incompatible_signal_interface(tmp_path, kind):
    dates, cfg, frames, targets = case()
    cfg["codes"] = list(frames)

    class Loader:
        def fetch(self, *args, **kwargs):
            return frames

    class Signal:
        def generate(self, data):
            return {"A.US": pd.Series(1.0, index=dates)}

    signal = Signal()
    if kind == "target_panel":
        signal.generate_target_panel = lambda data: targets
        signal.select_rebalance_targets = lambda scores, held: {"A.US": 1.0}
    elif kind == "ignores_exclusion":
        signal.select_rebalance_targets = lambda scores, held: {"A.US": 1.0}
        # Generate on first date, buy at second open, arm there, trigger at
        # third close, attempt prohibited reopen at fourth scheduled open.
        cfg["rebalance_mask"].append(str(dates[1].date()))
        frames["A.US"].loc[dates[1], "close"] = 106
    with pytest.raises(ValueError, match="actual-holdings|blocked campaign"):
        GlobalEquityEngine(cfg).run_backtest(cfg, Loader(), signal, tmp_path)
