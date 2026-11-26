"""Screen daily diffusive risk, total idiosyncratic risk and raw volatility."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_highlow_spread_20261126_v1.study import CONTROLS_CSV, GATE, LABELS_CSV, frame
from crypto_weekly_high_anchor_20261126_v1.study import COSTS, DAY, IndependentShardRead, SIDES, evaluate, positive_series
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write


WINDOW = 60
YEARS = (2025, 2026)
BTC = "BTC/USDT:USDT"
CANDIDATE = "core_crypto_low_diffusive_residual"
CONTROLS = ("core_crypto_low_total_residual", "core_crypto_low_raw_60d_volatility")


def calculate(prices, dates):
    daily = np.log(prices).diff()
    loc = daily.index.get_indexer(dates)
    assert np.all(loc >= WINDOW)
    windows = loc[:, None] + np.arange(1 - WINDOW, 1)
    assets = daily.to_numpy()[windows]
    market = daily[BTC].to_numpy()[windows]
    assert np.isfinite(market).all()
    centered_market = market - market.mean(axis=1, keepdims=True)
    centered_assets = assets - assets.mean(axis=1, keepdims=True)
    market_variance = np.square(centered_market).sum(axis=1)
    assert (market_variance > 0).all()
    beta = (centered_assets * centered_market[:, :, None]).sum(axis=1) / market_variance[:, None]
    residuals = centered_assets - centered_market[:, :, None] * beta[:, None, :]
    median = np.median(residuals, axis=1, keepdims=True)
    deviations = np.abs(residuals - median)
    mad = np.median(deviations, axis=1, keepdims=True)
    use = (deviations <= 3 * 1.4826 * mad) & (mad > 0)
    count = use.sum(axis=1)
    total = np.where(use, residuals, 0).sum(axis=1)
    average = np.divide(total, count, out=np.zeros_like(total), where=count > 0)
    error = np.where(use, np.square(residuals - average[:, None, :]), 0).sum(axis=1)
    diffusion = np.sqrt(np.divide(error, count, out=np.full_like(error, np.nan), where=count >= 45))
    raw, residual = assets.std(axis=1), residuals.std(axis=1)
    fields = {name: pd.DataFrame(values, index=dates, columns=daily.columns).where(values > 0)
              for name, values in (("raw", raw), ("residual", residual), ("diffusion", diffusion))}
    checks = 0
    for i in (0, len(dates) // 2, len(dates) - 1):
        for j in np.flatnonzero(np.isfinite(diffusion[i]))[:5]:
            design = np.column_stack((np.ones(WINDOW), market[i]))
            y = assets[i, :, j]
            direct = y - design @ np.linalg.lstsq(design, y, rcond=None)[0]
            np.testing.assert_allclose(residuals[i, :, j], direct, rtol=0, atol=1e-12)
            center = np.median(direct)
            dev = np.abs(direct - center)
            kept = direct[dev <= 3 * 1.4826 * np.median(dev)]
            np.testing.assert_allclose(diffusion[i, j], kept.std(), rtol=0, atol=1e-12)
            checks += 1
    return fields, checks


def prepared(market, eligible, calendar):
    reader = IndependentShardRead(market)
    pairs = list(dict.fromkeys([BTC, *eligible.columns]))
    price = pd.DataFrame({
        pair: positive_series(reader(pair, "1d-futures"), "close", positive_volume=True).shift(freq=DAY).reindex(calendar)
        for pair in pairs
    })
    dates = eligible.index
    fields, checks = calculate(price, dates)
    cut = dates[len(dates) // 2]
    prefix, _ = calculate(price.loc[:cut], dates[dates <= cut])
    for name, result in fields.items():
        pd.testing.assert_frame_equal(result.loc[:cut], prefix[name], check_exact=True)
    shared = eligible.copy()
    for result in fields.values():
        shared &= result.reindex(columns=eligible.columns).notna()
    chosen = dates[shared.sum(axis=1).ge(40)]
    fields["close"] = price.loc[dates]
    return {name: values.reindex(columns=eligible.columns).where(shared).loc[chosen] for name, values in fields.items()}, {
        "matched_weeks": len(chosen), "matched_rows": int(shared.loc[chosen].to_numpy().sum()),
        "loaded_daily_contracts": len(pairs), "checked_regressions": checks,
    }


def admission(out):
    pooled = out["pooled"]["native"]["with_funding"]
    shared = {
        "pooled_ic": pooled[CANDIDATE]["ic_mean"] > max(.03, *(pooled[n]["ic_mean"] for n in CONTROLS)),
        "annual_ic": all(out[str(y)]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0 for y in YEARS),
        "coverage": all(len(out[str(y)]["matched_economic_dates"]) >= 30 for y in YEARS),
    }
    by_side = {}
    for side in SIDES:
        flags = {}
        for cost in map(str, COSTS):
            totals = out["pooled"]["by_cost_bp"][cost]
            probe = totals[CANDIDATE][side]
            flags[f"tail_{cost}bp"] = probe is not None and all(
                probe["up_5pct"] > totals[c][side]["up_5pct"] and probe["down_5pct"] <= totals[c][side]["down_5pct"]
                for c in CONTROLS
            )
            for year in YEARS:
                net = out[str(year)]["by_cost_bp"][cost]
                flags[f"mean_{year}_{cost}bp"] = net[CANDIDATE][side] is not None and (
                    net[CANDIDATE][side]["mean"] > max(0, *(net[c][side]["mean"] for c in CONTROLS))
                )
        by_side[side] = {"advance": all(shared.values()) and all(flags.values()), "checks": flags}
    return {"shared": shared, "by_side": by_side}


def main():
    gate = receipt(GATE)
    market = read(checked(gate))["manifest"]
    observed_controls = CONTROLS_CSV["core_crypto_impact_sample_price_volatility"]
    sources = [Path(__file__), HERE / "protocol.json", *sorted((HERE / "zoo/core").glob("*.py")),
               observed_controls, *LABELS_CSV.values(), AGENT / "src/factors/registry.py",
               AGENT / "src/factors/factor_analysis_core.py", AGENT / "src/tools/factor_analysis_tool.py",
               HERE.parent / "crypto_highlow_spread_20261126_v1/study.py",
               HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
               FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py"]
    freeze = {"sources": [receipt(p) for p in sources], "gate": gate, "market": market, "orders_enabled": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert read(anchor) == freeze
    else:
        write(anchor, freeze)
    eligible = frame(observed_controls).notna()
    if BTC in eligible:
        eligible[BTC] = False
    labels = {field: frame(path) for field, path in LABELS_CSV.items()}
    assert all(x.index.equals(eligible.index) and x.columns.equals(eligible.columns) for x in labels.values())
    calendar = pd.date_range(eligible.index[0] - WINDOW * DAY, eligible.index[-1], freq="D")
    panel, checks = prepared(market, eligible, calendar)
    registry = Registry(zoo_root=HERE / "zoo")
    scores = {name: registry.compute(name, panel) for name in (CANDIDATE, *CONTROLS)}
    assert all(x.notna().equals(panel["close"].notna()) for x in scores.values())
    dates = panel["close"].index
    windows = {str(y): dates[dates.year == y] for y in YEARS} | {"pooled": dates}
    root = HERE / "diagnostics"
    root.mkdir()
    out = {
        window: evaluate(root / window, {n: x.loc[keep] for n, x in scores.items()},
                         {n: x.loc[keep] for n, x in labels.items()})
        for window, keep in windows.items()
    }
    result = {"freeze": receipt(anchor), "coverage": checks, "periods": out, "admission": admission(out),
              "native_factor_analysis_calls": 2 * len(scores) * len(windows), "orders_enabled": False}
    write(HERE / "result.json", result)
    print(checks, result["admission"], flush=True)


if __name__ == "__main__":
    main()
