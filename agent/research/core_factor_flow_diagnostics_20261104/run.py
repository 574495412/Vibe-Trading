"""Offline cross-sectional diagnostics using locally stored five-minute bars.

These are conditional price-label rank correlations, not account returns.
The observed universe and availability timestamps are not independently PIT-certified.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.factors.registry import Registry
from src.factors.zoo.core.crypto_residual_taker_flow_7 import prepare_weekly_panel

START = pd.Timestamp("2025-01-01", tz="UTC")
END = pd.Timestamp("2026-08-31", tz="UTC")
MAJORS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT")
IDS = ("core_crypto_residual_momentum_30_14", "core_crypto_taker_imbalance_7",
       "core_crypto_residual_taker_flow_7", "core_market_residual_momentum_126_63")


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def daily_from_5m(frame):
    """Require each of 288 intervals and all input values for a daily bar."""
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC":
        raise ValueError("5m index must be UTC")
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError("5m timestamps must be unique and sorted")
    if not (frame.index == frame.index.floor("5min")).all():
        raise ValueError("5m candle timestamps are misaligned")
    buy_col = "taker_buy_quote_volume" if "taker_buy_quote_volume" in frame else "taker_quote_volume"
    if not {"close", "quote_volume", buy_col} <= set(frame.columns):
        raise ValueError("source lacks actual taker quote volume")
    x = frame[["close", "quote_volume", buy_col]].astype(float).copy()
    x.columns = ["close", "quote_volume", "taker_buy_quote_volume"]
    valid = np.isfinite(x).all(axis=1) & (x.close > 0) & (x.quote_volume > 0)
    valid &= (x.taker_buy_quote_volume >= 0) & (x.taker_buy_quote_volume <= x.quote_volume)
    for flag in ("price_usable", "auxiliary_usable", "full_source_candle_duration"):
        if flag in frame:
            valid &= frame[flag].fillna(False).astype(bool)
    x = x.where(valid)
    groups = x.resample("1D")
    daily = pd.DataFrame({"close": groups.close.last(), "quote_volume": groups.quote_volume.sum(min_count=288),
                          "taker_buy_quote_volume": groups.taker_buy_quote_volume.sum(min_count=288)})
    counts = groups.close.count()
    daily = daily.where(counts.eq(288), axis=0)
    return daily.reindex(pd.date_range(START, END, freq="D"))


def evaluate(daily, *, include_scores=False):
    """Return weekly common-sample Spearman IC of scores vs future close labels."""
    close = daily["close"]
    returns = close.pct_change(fill_method=None)
    market = returns.mean(axis=1).where(returns.notna().sum(axis=1) >= 10)
    market_panel = pd.DataFrame({s: market for s in close.columns})
    registry = Registry()
    scores = {
        IDS[0]: registry.compute(IDS[0], {"close": close, "market_return": market_panel}),
        IDS[1]: registry.compute(IDS[1], daily),
    }
    benchmark = pd.DataFrame({s: close["BTCUSDT"] for s in close.columns})
    scores[IDS[3]] = registry.compute(IDS[3], {"close": close, "benchmark_close": benchmark})
    scores[IDS[3]]["BTCUSDT"] = np.nan  # BTC is the benchmark, not a ranked asset.
    decisions = pd.date_range("2025-02-17 00:05", "2026-08-24 00:05", freq="7D", tz="UTC")
    universe = pd.DataFrame(True, index=decisions, columns=close.columns)
    assumed_times = pd.DataFrame({s: decisions for s in close.columns}, index=decisions)
    weekly = prepare_weekly_panel(daily, universe, assumed_times, assumed_times)
    scores[IDS[2]] = registry.compute(IDS[2], weekly)
    labels = decisions - pd.Timedelta(days=1, minutes=5)
    target = close.shift(-7).div(close).sub(1).reindex(labels).set_axis(decisions)
    for ident in (IDS[0], IDS[1], IDS[3]):
        scores[ident] = scores[ident].reindex(labels).set_axis(decisions)
    result = []
    for decision in decisions:
        cohort = target.loc[decision].notna()
        for ident in IDS[:3]:
            cohort &= scores[ident].loc[decision].notna()
        names = close.columns[cohort]
        if len(names) < 10:
            for ident in IDS[:3]:
                result.append({"decision_utc": decision.isoformat(), "factor_id": ident,
                               "paired_assets": len(names), "spearman_ic": None,
                               "unknown_reason": "fewer_than_10_common_assets"})
        else:
            y = target.loc[decision, names].rank(method="average")
            for ident in IDS[:3]:
                x = scores[ident].loc[decision, names].rank(method="average")
                ic = x.corr(y)
                result.append({"decision_utc": decision.isoformat(), "factor_id": ident,
                               "paired_assets": len(names), "spearman_ic": float(ic) if pd.notna(ic) else None,
                               "unknown_reason": "" if pd.notna(ic) else "constant_ranks"})
        names = close.columns[target.loc[decision].notna() & scores[IDS[3]].loc[decision].notna()]
        ic = scores[IDS[3]].loc[decision, names].rank().corr(target.loc[decision, names].rank()) if len(names) >= 10 else np.nan
        result.append({"decision_utc": decision.isoformat(), "factor_id": IDS[3],
                       "paired_assets": len(names), "spearman_ic": float(ic) if pd.notna(ic) else None,
                       "unknown_reason": "" if pd.notna(ic) else "fewer_than_10_or_constant_ranks"})
    result = pd.DataFrame(result, columns=["decision_utc", "factor_id", "paired_assets", "spearman_ic", "unknown_reason"])
    return (result, scores) if include_scores else result


def event_ledger(scores, execution_prices):
    """Fixed initial gross-one fee model. Funding and real execution remain unknown."""
    events, legs = [], []
    for ident, panel in scores.items():
        for decision, row in panel.iterrows():
            available = row.dropna().sort_index()
            if len(available) < 10:
                events.append({"decision_utc": decision.isoformat(), "factor_id": ident,
                               "signal_assets": len(available), "status": "unknown_insufficient_signals",
                               "price_pnl_after_model_fees_excluding_funding": None})
                continue
            ordered = sorted(available.index, key=lambda s: (available[s], s))
            count = math.ceil(len(ordered) / 5)
            selected = [(s, -1) for s in ordered[:count]] + [(s, 1) for s in ordered[-count:]]
            entry_at, exit_at = decision + pd.Timedelta(minutes=5), decision + pd.Timedelta(days=7, minutes=5)
            amount, cost, valid = 0.0, 0.0, True
            for symbol, direction in selected:
                entry = execution_prices.at[entry_at, symbol]
                exit_price = execution_prices.at[exit_at, symbol]
                known = pd.notna(entry) and pd.notna(exit_price) and entry > 0 and exit_price > 0
                pnl = direction * 0.5 / count * (exit_price / entry - 1) if known else None
                fee = 0.0013 * 0.5 / count * (1 + exit_price / entry) if known else None
                valid &= known
                if known:
                    amount += pnl
                    cost += fee
                legs.append({"decision_utc": decision.isoformat(), "factor_id": ident,
                             "symbol": symbol, "direction": direction, "initial_notional": 0.5 / count,
                             "entry_at_utc": entry_at.isoformat(), "exit_at_utc": exit_at.isoformat(),
                             "entry_open_proxy": entry if known else None, "exit_open_proxy": exit_price if known else None,
                             "price_pnl": pnl, "model_trading_cost": fee})
            events.append({"decision_utc": decision.isoformat(), "factor_id": ident,
                           "signal_assets": len(available), "status": "fee_only_funding_unknown" if valid else "unknown_price",
                           "price_pnl_after_model_fees_excluding_funding": amount - cost if valid else None})
    return pd.DataFrame(events), pd.DataFrame(legs)


def run(expanded, majors, output):
    files = {p.name.removesuffix("_5m.parquet"): p for p in expanded.glob("*_5m.parquet")}
    for symbol in MAJORS:
        files[symbol] = majors / f"{symbol}_5m.parquet"
    frames, sources, skipped, prices = {}, [], [], {}
    for symbol, path in sorted(files.items()):
        if not path.is_file():
            skipped.append({"symbol": symbol, "reason": "file_missing"})
            continue
        frame = pd.read_parquet(path)
        if not {"taker_buy_quote_volume", "taker_quote_volume"}.intersection(frame.columns):
            skipped.append({"symbol": symbol, "reason": "taker_quote_volume_missing"})
            continue
        daily = daily_from_5m(frame)
        execution_stamps = pd.date_range("2025-02-17 00:10", "2026-08-31 00:10", freq="7D", tz="UTC")
        raw_prices = frame["open"].astype(float)
        if "price_usable" in frame:
            raw_prices = raw_prices.where(frame["price_usable"].fillna(False).astype(bool))
        prices[symbol] = raw_prices.where(np.isfinite(raw_prices) & (raw_prices > 0)).reindex(execution_stamps)
        frames[symbol] = daily
        sources.append({"symbol": symbol, "path": str(path.resolve()), "sha256": sha(path),
                        "complete_daily_bars": int(daily.close.notna().sum())})
    if len(frames) < 10:
        raise ValueError("fewer than ten assets with taker-volume source")
    panels = {field: pd.DataFrame({symbol: x[field] for symbol, x in frames.items()})
              for field in ("close", "quote_volume", "taker_buy_quote_volume")}
    result, scores = evaluate(panels, include_scores=True)
    events, legs = event_ledger(scores, pd.DataFrame(prices))
    output.mkdir(parents=True, exist_ok=False)
    csv = output / "weekly_ic.csv"
    result.to_csv(csv, index=False)
    events.to_csv(output / "fee_only_events.csv", index=False)
    legs.to_csv(output / "fee_only_legs.csv", index=False)
    summaries = {}
    for ident in IDS:
        subset = result[result.factor_id == ident]
        observed = subset.spearman_ic.dropna()
        summaries[ident] = {"scheduled_events": len(subset), "known_events": len(observed),
                            "unknown_events": len(subset) - len(observed),
                            "mean_ic": float(observed.mean()) if len(observed) else None,
                            "positive_fraction": float((observed > 0).mean()) if len(observed) else None}
    receipt = {"schema": "crypto-flow-offline-diagnostic.v1", "orders_enabled": False,
               "production_eligible": False, "data_start": str(START), "data_end": str(END),
               "selected_sources": len(sources), "skipped": skipped, "sources": sources,
               "script_sha256": sha(Path(__file__)), "weekly_ic_sha256": sha(csv), "summary": summaries,
               "factor_source_sha256": {ident: sha(Path(importlib.util.find_spec(Registry().get(ident).module_path).origin))
                                         for ident in IDS},
               "fee_only_events_sha256": sha(output / "fee_only_events.csv"),
               "fee_only_legs_sha256": sha(output / "fee_only_legs.csv"),
               "scope": "weekly rank correlation with forward close labels; not tradable PnL",
               "limits": ["historical selected universe; no PIT membership verification",
                          "00:05 feature and universe availability assumed, not certified",
                          "labels use closing prices, not executable fills",
                          "fee-only event ledger assumes full liquidation and reopening each week, 10bp fees plus 3bp slippage per side",
                          "no funding, leverage, margin, actual fills, or continuous account simulation",
                          "126/63 factor uses BTC perpetual close as a single-market price proxy, not a market-index total return",
                          "research is on previously observed data, not independent out-of-sample"]}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expanded", type=Path, required=True)
    p.add_argument("--majors", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(run(args.expanded, args.majors, args.output)["summary"], indent=2))
