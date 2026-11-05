"""Offline historical rank diagnostic; not a strategy or executable account."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.factors.registry import Registry

FACTORS = (
    "core_crypto_breakout_recency_20",
    "core_crypto_neg_abnormal_volume_30",
    "core_crypto_neg_idio_vol_30",
    "core_crypto_neg_max_return_7",
    "core_crypto_neg_salience_30",
    "core_crypto_neg_second_moment_30",
    "core_crypto_neg_skew_30",
    "core_crypto_neg_upsemivar_30",
    "core_low_volatility_63",
    "core_path_efficiency_63",
    "core_risk_adjusted_momentum_252_21",
)
START = pd.Timestamp("2024-12-31", tz="UTC")
END = pd.Timestamp("2026-08-31", tz="UTC")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def daily_inputs(frame: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Require all 288 distinct valid bars, including the closing bar, per UTC day."""
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC":
        raise ValueError("5m bars must have a UTC index")
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError("5m bars must be unique and ordered")
    if not (frame.index == frame.index.floor("5min")).all():
        raise ValueError("5m labels must be aligned")
    good = frame["price_usable"].fillna(False) & np.isfinite(frame["close"]) & (frame["close"] > 0)
    good &= np.isfinite(frame["volume"]) & (frame["volume"] >= 0)
    valid = frame.loc[good, ["close", "volume"]]
    by_day = valid.resample("D")
    out = pd.DataFrame({"close": by_day["close"].last(), "volume": by_day["volume"].sum(),
                        "count": by_day["close"].count()}).reindex(index)
    out.loc[out["count"] != 288, ["close", "volume"]] = np.nan
    return out


def common_events(rows: pd.DataFrame, factor_count: int) -> pd.DataFrame:
    """Retain dates only when every factor has a defined IC on identical assets."""
    return rows.groupby("signal_close_day").filter(
        lambda group: len(group) == factor_count and group["ic"].notna().all()
        and group["paired_symbols"].nunique() == 1
    )


def run(market: Path, funding: Path, output: Path) -> dict:
    # Reuse the prior 40-asset study's acquired names, not a fresh strategy
    # selection. Historical membership and the acquisition set are not certified.
    symbols = sorted(path.name.removesuffix("_exact.parquet") for path in funding.glob("*_exact.parquet"))
    if "BTCUSDT" not in symbols:
        raise ValueError("explicit BTC benchmark missing")
    calendar = pd.date_range(START, END, freq="D")
    close, volume, audits = {}, {}, {}
    for symbol in symbols:
        path = market / f"{symbol}_5m.parquet"
        if not path.is_file():
            audits[symbol] = {"missing_file": True}
            continue
        frame = pd.read_parquet(path, columns=["close", "volume", "price_usable"])
        daily = daily_inputs(frame, calendar)
        close[symbol], volume[symbol] = daily["close"], daily["volume"]
        audits[symbol] = {"sha256": digest(path), "rows": len(frame),
                          "valid_days": int(daily["close"].notna().sum()),
                          "missing_or_incomplete_days": int(daily["close"].isna().sum())}
    panel = {"close": pd.DataFrame(close, index=calendar), "volume": pd.DataFrame(volume, index=calendar)}
    if "BTCUSDT" not in panel["close"]:
        raise ValueError("BTC market file missing")
    registry = Registry()
    records = []
    # Sunday close labels are observably complete at the next Monday 00:00.
    for factor in FACTORS:
        score = registry.compute(factor, panel)
        for day in calendar[(calendar.weekday == 6) & (calendar >= pd.Timestamp("2025-02-02", tz="UTC"))]:
            exit_day = day + pd.Timedelta(days=7)
            if exit_day not in calendar:
                continue
            s = score.loc[day].drop(labels="BTCUSDT", errors="ignore")
            entry, exit_price = panel["close"].loc[day], panel["close"].loc[exit_day]
            forward = (exit_price / entry - 1).reindex(s.index)
            paired = pd.DataFrame({"score": s, "forward": forward}).dropna()
            pairs = len(paired)
            ic = paired["score"].corr(paired["forward"], method="spearman") if pairs >= 10 else None
            records.append({"factor": factor, "signal_close_day": day.isoformat(),
                            "assumed_observation_at": (day + pd.Timedelta(days=1, minutes=5)).isoformat(),
                            "exit_close_day": exit_day.isoformat(), "eligible_scores": int(s.notna().sum()),
                            "paired_outcomes": pairs, "paired_symbols": ",".join(sorted(paired.index)),
                            "ic": float(ic) if pd.notna(ic) else None})
    rows = pd.DataFrame(records)
    # Compare factors only on dates where every factor has the exact same
    # observed assets and a defined IC. Long warmups make the early dates
    # ineligible; count and retain them in the unfiltered per-factor output.
    eligible = common_events(rows, len(FACTORS))
    summary = {}
    for factor, group in rows.groupby("factor", sort=True):
        valid = group["ic"].dropna()
        summary[factor] = {"events": len(group), "valid_ic_events": len(valid),
                           "mean_ic": float(valid.mean()) if len(valid) else None,
                           "median_paired_outcomes": float(group["paired_outcomes"].median()),
                           "minimum_paired_outcomes": int(group["paired_outcomes"].min())}
    common_summary = {}
    for factor, group in eligible.groupby("factor", sort=True):
        common_summary[factor] = {"events": len(group), "mean_ic": float(group["ic"].mean())}
    output.mkdir(parents=True, exist_ok=True)
    rows.to_csv(output / "weekly_ic.csv", index=False)
    result = {"schema": "historical-price-rank-diagnostic.v1", "source_market": str(market),
              "universe_source": str(funding), "symbols": symbols, "source_audit": audits,
              "sample_start": "2025-02-02", "sample_end_signal": str(rows["signal_close_day"].max()),
              "outcomes": "seven-day Sunday-close to Sunday-close price return",
              "decision_boundary": "assumes Sunday bars are available Monday 00:05 UTC; no actual publication latency or fill is certified",
              "common_sample": {"events": int(eligible["signal_close_day"].nunique()),
                  "first_signal": str(eligible["signal_close_day"].min()) if not eligible.empty else None,
                  "last_signal": str(eligible["signal_close_day"].max()) if not eligible.empty else None,
                  "same_paired_symbols_across_all_factors": bool(not eligible.empty), "summary": common_summary},
              "summary": summary, "costs": None, "funding": None, "returns_account": False,
              "limitations": ["post-hoc repeatedly examined data and prior acquisition set",
                  "future survival and contract lifecycle not independently certified",
                  "close-to-close labels are statistical observations, not executable fills",
                  "no costs, funding cashflow, continuous portfolio, or independent out-of-sample validation"],
              "registry_sources_sha256": {factor: digest(Path(registry._py_paths[factor])) for factor in FACTORS}}
    (output / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market", type=Path, required=True)
    parser.add_argument("--funding", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.market, args.funding, args.output)
