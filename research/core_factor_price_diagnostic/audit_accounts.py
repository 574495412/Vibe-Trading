"""Rebuild each conditional cash/position/equity series from its ledgers."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

out = Path(sys.argv[1])
report = json.loads((out / "accounts.json").read_text())
trades = pd.read_csv(out / "trades.csv")
funding = pd.read_csv(out / "observed_funding.csv")
curve = pd.read_csv(out / "daily_equity.csv")
market = Path(report["market_source"])
symbols = report["symbols"]
times = pd.DatetimeIndex(pd.to_datetime(sorted(curve["time"].unique()), utc=True))
prices = pd.DataFrame(index=times, columns=symbols, dtype=float)
for symbol in symbols:
    bars = pd.read_parquet(market / f"{symbol}_5m.parquet", columns=["open"])
    prices[symbol] = bars.reindex(times)["open"]
if prices.isna().any().any():
    raise ValueError("audit cannot obtain recorded reference prices")

trade_groups = {k: v for k, v in trades.groupby(["factor", "policy", "scenario", "time"])}
fund_groups = {k: v for k, v in funding.groupby(["factor", "policy", "end"])}
max_cash_error = max_equity_error = max_price_error = max_cost_error = 0.0
for (factor, policy, scenario), account in curve.groupby(["factor", "policy", "scenario"]):
    cash = report["initial_per_independent_case"]
    qty = pd.Series(0., index=symbols)
    for row in account.itertuples(index=False):
        key = (factor, policy, scenario, row.time)
        if scenario.startswith("observed_"):
            block = fund_groups.get((factor, policy, row.time))
            if block is not None:
                for entry in block.itertuples(index=False):
                    if not np.isclose(qty[entry.symbol], entry.held_quantity, rtol=1e-10, atol=1e-10):
                        raise AssertionError("funding quantity does not match held inventory")
                    if pd.notna(entry.observed_mark_rate_sum):
                        payment = -entry.held_quantity * entry.observed_mark_rate_sum
                        if not np.isclose(payment, entry.observed_cashflow, rtol=1e-10, atol=1e-10):
                            raise AssertionError("incorrect observed funding cashflow")
                        cash += payment
                    elif pd.notna(entry.observed_cashflow):
                        raise AssertionError("unknown funding recorded as a cashflow")
        block = trade_groups.get(key)
        if block is not None:
            for entry in block.itertuples(index=False):
                reference = prices.loc[pd.Timestamp(row.time), entry.symbol]
                max_price_error = max(max_price_error, abs(reference - entry.price))
                expected_cost = abs(entry.delta_quantity) * entry.price * 0.0013
                max_cost_error = max(max_cost_error, abs(expected_cost - entry.assumed_cost))
                cash -= entry.delta_quantity * entry.price + entry.assumed_cost
                qty[entry.symbol] += entry.delta_quantity
                if not np.isclose(qty[entry.symbol], entry.quantity_after, rtol=1e-10, atol=1e-10):
                    raise AssertionError("trade ledger quantity mismatch")
        reconstructed = cash + float(np.dot(qty.to_numpy(), prices.loc[pd.Timestamp(row.time)].to_numpy()))
        max_cash_error = max(max_cash_error, abs(cash - row.cash))
        max_equity_error = max(max_equity_error, abs(reconstructed - row.equity))
    if np.abs(qty).max() > 1e-10:
        raise AssertionError("positions remain after modeled liquidation")
if max(max_cash_error, max_equity_error, max_price_error, max_cost_error) > 1e-8:
    raise AssertionError("ledger reconciliation exceeded tolerance")
(out / "independent_ledger_audit.json").write_text(json.dumps({
    "scope": "cash, observed funding arithmetic, quantities, assumed costs, source open marks, equity, final flat",
    "accounts": int(curve.groupby(["factor", "policy", "scenario"]).ngroups),
    "max_cash_error": max_cash_error, "max_equity_error": max_equity_error,
    "max_reference_price_error": max_price_error, "max_cost_error": max_cost_error,
    "limitation": "does not certify funding event completeness, order fills, exchange rules, or data provenance"
}, indent=2) + "\n")
