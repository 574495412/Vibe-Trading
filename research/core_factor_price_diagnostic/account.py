"""Offline conditional account replays for previously observed crypto factors.

No brokerage, credentials, or orders. Actual funding cashflows remain unknown.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.factors.registry import Registry
from research.core_factor_price_diagnostic.run import FACTORS, daily_inputs, digest

INITIAL = 1000 / 22
RATE = 0.0013
FIRST = pd.Timestamp("2025-09-15 00:05", tz="UTC")
LAST = pd.Timestamp("2026-08-31 00:05", tz="UTC")
DATA_START = pd.Timestamp("2024-12-31", tz="UTC")
DATA_END = pd.Timestamp("2026-08-31", tz="UTC")


def trade(cash, quantity, prices, target, rate=RATE):
    """Target post-cost equity, so a fully long target does not borrow fees."""
    nav = float(cash + np.dot(quantity, prices))
    if not np.isfinite(nav) or nav <= 0:
        raise ValueError("nonpositive or unknown equity: replay stopped")
    if np.abs(target).sum() > 1 + 1e-12 or rate < 0 or rate >= 1:
        raise ValueError("unsupported target or cost rate")
    holdings_value = quantity * prices
    if rate * np.abs(holdings_value).sum() >= nav:
        raise ValueError("insufficient equity to liquidate")
    # x + cost(target*x - existing holdings) = pre-trade equity. With gross
    # target <= 1 and rate < 1 the left side is strictly increasing.
    lower, upper = 0.0, nav
    for _ in range(64):
        mid = (lower + upper) / 2
        if mid + rate * np.abs(target * mid - holdings_value).sum() > nav:
            upper = mid
        else:
            lower = mid
    desired = target * lower / prices
    delta = desired - quantity
    cost = float(np.sum(np.abs(delta) * prices) * rate)
    return cash - float(np.dot(delta, prices)) - cost, desired, delta, cost, nav


def holdings(scores, mode):
    """Five strongest/weakest; alphabetical symbols break score ties."""
    if len(scores) != 25 or not np.isfinite(scores.to_numpy(dtype=float)).all():
        raise ValueError("a score is unknown; do not substitute or rerank")
    ranked = sorted(scores.index, key=lambda s: (-scores[s], s))
    weights = pd.Series(0.0, index=scores.index)
    if mode == "long":
        weights.loc[ranked[:5]] = 0.2
    elif mode == "long_short":
        weights.loc[ranked[:5]] = 0.1
        weights.loc[ranked[-5:]] = -0.1
    elif mode == "equal":
        weights.loc[:] = 1 / len(scores)
    else:
        raise ValueError("unknown portfolio policy")
    return weights


def observed_funding_flow(quantity, mark_rate_products):
    """Sum observed cashflows; NaN marks absent evidence, not a known zero."""
    known = np.isfinite(mark_rate_products) & (quantity != 0)
    return -float(np.dot(quantity[known], mark_rate_products[known]))


def run(market, funding, source_report, output, delay_minutes=0):
    prior = json.loads(source_report.read_text())
    symbols = sorted(s for s, info in prior["source_audit"].items()
                     if not info.get("missing_file") and s != "BTCUSDT")
    if len(symbols) != 25:
        raise ValueError("research contract requires the existing 25-asset sample")
    calendar = pd.date_range(DATA_START, DATA_END, freq="D")
    first = FIRST + pd.Timedelta(minutes=delay_minutes)
    last = LAST + pd.Timedelta(minutes=delay_minutes)
    offset = pd.Timedelta(minutes=5 + delay_minutes)
    clocks = pd.date_range(first, last, freq="D")
    close, volume, execution, executable, inputs = {}, {}, {}, {}, {}
    for symbol in ["BTCUSDT"] + symbols:
        path = market / f"{symbol}_5m.parquet"
        if digest(path) != prior["source_audit"][symbol]["sha256"]:
            raise ValueError(f"changed price input {symbol}")
        bars = pd.read_parquet(path)
        daily = daily_inputs(bars, calendar)
        close[symbol], volume[symbol] = daily["close"], daily["volume"]
        if symbol != "BTCUSDT":
            selected = bars.reindex(clocks)
            if selected["open"].isna().any() or not selected["price_usable"].fillna(False).all():
                raise ValueError(f"missing daily reference prices: {symbol}")
            if not np.isfinite(selected["open"]).all() or not (selected["open"] > 0).all():
                raise ValueError(f"invalid daily reference prices: {symbol}")
            execution[symbol] = selected["open"].to_numpy(dtype=float)
            executable[symbol] = selected["execution_liquidity_usable"].fillna(False).to_numpy(dtype=bool)
            inputs[symbol] = {"price_sha256": digest(path),
                              "reference_bars_liquidity_flag_false": int((~selected["execution_liquidity_usable"].fillna(False)).sum())}
    panel = {"close": pd.DataFrame(close, index=calendar), "volume": pd.DataFrame(volume, index=calendar)}
    execution = pd.DataFrame(execution, index=clocks, columns=symbols)
    executable = pd.DataFrame(executable, index=clocks, columns=symbols)
    registry = Registry()
    signals = {factor: registry.compute(factor, panel)[symbols] for factor in FACTORS}
    signal_days = [clock.normalize() - pd.Timedelta(days=1) for clock in clocks[:-1] if clock.weekday() == 0]
    if len(signal_days) != 50 or any(signals[factor].loc[signal_days].isna().any().any() for factor in FACTORS):
        raise ValueError("signal sample is incomplete")

    # Each bin records the sum of the known rate*mark products from observations
    # after the prior mark through this day's mark. No claim is made
    # about the schedule or unobserved events.
    observed = pd.DataFrame(index=clocks, columns=symbols, dtype=float)
    event_count = pd.DataFrame(index=clocks, columns=symbols, dtype=int)
    for symbol in symbols:
        path = funding / f"{symbol}_exact.parquet"
        data = pd.read_parquet(path)
        if not data.index.is_unique or not data.index.is_monotonic_increasing or str(data.index.tz) != "UTC":
            raise ValueError(f"invalid funding times: {symbol}")
        if not data["rate_time_usable"].all() or not data["held_cash_mark_usable"].all():
            raise ValueError(f"unknown observed funding rate/mark: {symbol}")
        if not np.isfinite(data["funding_rate"]).all() or not np.isfinite(data["mark"]).all() or (data["mark"] <= 0).any():
            raise ValueError(f"invalid funding values: {symbol}")
        labels = (data.index - offset).ceil("D") + offset
        value = pd.Series(data["funding_rate"].to_numpy() * data["mark"].to_numpy(), index=labels)
        sums = value.groupby(level=0).sum()
        counts = value.groupby(level=0).size()
        observed[symbol] = sums.reindex(clocks)
        event_count[symbol] = counts.reindex(clocks).fillna(0).astype(int)
        inputs[symbol]["funding_sha256"] = digest(path)
        inputs[symbol]["all_observed_payable_certified"] = bool(data["payable_cashflow_certified"].all())

    ledger, funding_ledger, curve, summaries = [], [], [], []
    portfolios = [(factor, mode) for factor in FACTORS for mode in ("long", "long_short")]
    portfolios.append(("same_universe_equal_weight_reference", "equal"))
    for factor, mode in portfolios:
        for case in ("price_minus_assumed_cost_excluding_funding", "observed_funding_sensitivity_not_complete"):
            quantity = np.zeros(len(symbols))
            cash, total_cost, total_observed = INITIAL, 0.0, 0.0
            missing_held_intervals = 0
            for i, clock in enumerate(clocks):
                prices = execution.loc[clock].to_numpy()
                count = event_count.loc[clock].to_numpy(dtype=int)
                if i:
                    missing_held_intervals += int(((quantity != 0) & (count == 0)).sum())
                    if case.startswith("observed_"):
                        products = observed.loc[clock].to_numpy(dtype=float)
                        # Only observed events are summed; an absent event remains
                        # explicitly unknown and is counted above, not certified zero.
                        flow = observed_funding_flow(quantity, products)
                        cash += flow
                        total_observed += flow
                        for j in np.flatnonzero(quantity != 0):
                            funding_ledger.append({"factor": factor, "policy": mode, "end": clock.isoformat(),
                                "symbol": symbols[j], "held_quantity": quantity[j], "observed_events": count[j],
                                "observed_mark_rate_sum": products[j] if np.isfinite(products[j]) else None,
                                "observed_cashflow": -quantity[j] * products[j] if np.isfinite(products[j]) else None,
                                "funding_completeness_certified": False})
                rebalance = clock.weekday() == 0 and clock != last
                finish = clock == last
                if rebalance or finish:
                    score = signals[factor].loc[clock.normalize() - pd.Timedelta(days=1)] if mode != "equal" else pd.Series(0., index=symbols)
                    weights = holdings(score, mode).to_numpy() if rebalance else np.zeros(len(symbols))
                    cash, quantity, delta, cost, before = trade(cash, quantity, prices, weights)
                    if np.any((delta != 0) & ~executable.loc[clock].to_numpy(dtype=bool)):
                        raise ValueError(f"unusable reference fill bar: {factor} {clock}")
                    total_cost += cost
                    for j, symbol in enumerate(symbols):
                        if delta[j] != 0:
                            ledger.append({"scenario": case, "factor": factor, "policy": mode,
                                "time": clock.isoformat(), "symbol": symbol, "price": prices[j],
                                "delta_quantity": delta[j], "quantity_after": quantity[j],
                                "target_weight_after_cost": weights[j],
                                "assumed_cost": abs(delta[j]) * prices[j] * RATE,
                                "pre_trade_equity": before})
                equity = float(cash + np.dot(quantity, prices))
                curve.append({"scenario": case, "factor": factor, "policy": mode,
                              "time": clock.isoformat(), "cash": cash, "equity": equity,
                              "gross_notional": float(np.dot(np.abs(quantity), prices))})
            series = pd.Series([INITIAL] + [row["equity"] for row in curve
                if row["scenario"] == case and row["factor"] == factor and row["policy"] == mode])
            summaries.append({"scenario": case, "factor": factor, "policy": mode, "initial": INITIAL,
                "conditional_equity": float(series.iloc[-1]), "conditional_return_fraction": float(series.iloc[-1] / INITIAL - 1),
                "max_drawdown_daily_marks": float((1 - series / series.cummax()).max()),
                "assumed_cost": total_cost, "observed_funding_only": total_observed if case.startswith("observed_") else None,
                "held_asset_days_without_observed_funding_events": missing_held_intervals,
                "actual_complete_funding_and_net_return": None})
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(ledger).to_csv(output / "trades.csv", index=False)
    pd.DataFrame(funding_ledger).to_csv(output / "observed_funding.csv", index=False)
    pd.DataFrame(curve).to_csv(output / "daily_equity.csv", index=False)
    report = {"schema": "offline-factor-account-conditional.v1", "initial_per_independent_case": INITIAL,
        "scope": "22 independently modeled factor-policy cases, plus separate equal-weight reference; no combined executable account",
        "start": first.isoformat(), "liquidation": last.isoformat(), "delay_minutes": delay_minutes, "symbols": symbols,
        "market_source": str(market), "funding_source": str(funding),
        "source_report_sha256": digest(source_report), "factor_sources_sha256": prior["registry_sources_sha256"], "inputs": inputs,
        "funding_receipts_certified": False, "summary": summaries,
        "limitations": ["previously viewed sample and hindsight acquisition set",
          "reference-bar open fills and 13bp each traded side are assumptions",
          "fractional positions, no exchange minimum, lot step, margin or liquidation model",
          "funding file completeness and actual payable cashflow are not certified",
          "daily reference marks do not measure intraday maximum drawdown",
          "no merged portfolio result and no live trading"]}
    (output / "accounts.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market", type=Path, required=True)
    parser.add_argument("--funding", type=Path, required=True)
    parser.add_argument("--source-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--delay-minutes", type=int, choices=(0, 5), default=0)
    args = parser.parse_args()
    run(args.market, args.funding, args.source_report, args.output, args.delay_minutes)
