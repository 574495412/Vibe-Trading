"""Integration checks for the restored, historically classified core zoo."""

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry, RegistryError


def test_core_registry_inventory_and_research_stages():
    registry = Registry()
    core = registry.list(zoo="core")
    assert len(core) == 36
    assert registry.health()["failed"] == 0, registry.health()["errors"]
    stages = {stage: {name for name in core if registry.get(name).meta["stage"] == stage}
              for stage in ("upstream", "research", "validated")}
    assert stages["upstream"] == {
        "core_momentum_252_21", "core_negaccr", "core_spot_trend_28d"
    }
    assert stages["validated"] == {
        "core_crypto_neg_max_return_7", "core_crypto_neg_salience_30",
        "core_crypto_neg_second_moment_30", "core_crypto_neg_skew_30",
        "core_crypto_neg_upsemivar_30", "core_crypto_residual_taker_flow_7",
    }
    assert len(stages["research"]) == 27
    assert {"core_earnings_common_rank", "core_momentum_common_rank",
            "core_equity_max_month", "core_equity_fip_id", "core_equity_fip_pret",
            "core_sue_monthly", "core_equity_lowvol36m", "core_equity_mom12m",
            "core_equity_npy24m"} <= stages["research"]


def test_core_registry_computes_spot_trend_and_preserves_gap():
    index = pd.date_range("2024-01-01", periods=100, freq="D", tz="UTC")
    close = pd.DataFrame({"BTC": np.arange(100, dtype=float) + 100}, index=index)
    close.iloc[50, 0] = np.nan
    result = Registry().compute("core_spot_trend_28d", {"close": close})
    assert result.loc[index[49], "BTC"] == pytest.approx(149 / 121 - 1)
    assert np.isnan(result.loc[index[50], "BTC"])
    assert np.isnan(result.loc[index[78], "BTC"])
    assert result.loc[index[79], "BTC"] == pytest.approx(179 / 151 - 1)


def test_core_registry_second_moment_and_future_independence():
    index = pd.date_range("2024-01-01", periods=100, freq="D", tz="UTC")
    returns = np.linspace(-0.02, 0.03, len(index) - 1)
    close = pd.DataFrame({"BTC": 100 * np.exp(np.r_[0, np.cumsum(returns)])}, index=index)
    registry = Registry()
    original = registry.compute("core_crypto_neg_second_moment_30", {"close": close})
    assert original.iloc[60, 0] == pytest.approx(-np.mean(returns[30:60] ** 2))
    changed = close.copy()
    changed.iloc[61:] *= 2
    perturbed = registry.compute("core_crypto_neg_second_moment_30", {"close": changed})
    pd.testing.assert_frame_equal(original.iloc[:61], perturbed.iloc[:61])


def test_registry_rejects_invalid_research_stage(tmp_path):
    zoo = tmp_path / "bad"
    zoo.mkdir()
    (zoo / "one.py").write_text('''
__alpha_meta__ = {
    "id": "bad_one", "theme": ["momentum"], "formula_latex": "close",
    "columns_required": ["close"], "universe": ["crypto"], "frequency": ["1d"],
    "decay_horizon": 1, "min_warmup_bars": 1, "stage": "production"
}
''')
    registry = Registry(zoo_root=tmp_path)
    assert registry.health()["failed"] == 1
    assert "validation" in registry.health()["errors"][0]["reason"]


@pytest.fixture(scope="module")
def core_panels():
    """Complete synthetic panels exercise each distinct core input contract."""
    rng = np.random.default_rng(842)
    # A complete twelve-month formation window plus a skipped month must
    # leave enough post-warmup observations for the native NaN quality gate.
    index = pd.date_range("2023-01-01", periods=800, freq="D", tz="UTC")
    symbols = ["BTCUSDT"] + [f"S{i}" for i in range(11)]
    shape = (len(index), len(symbols))

    def frame(values):
        return pd.DataFrame(values, index=index, columns=symbols)

    close = frame(100 * np.exp(np.cumsum(rng.normal(0.001, 0.02, shape), axis=0)))
    panel = {"close": close, "volume": frame(rng.uniform(100, 1000, shape))}
    panel.update({name: frame(rng.uniform(1, 100, shape)) for name in (
        "fund:cfo", "fund:cash", "fund:total_assets", "fund:previous_cfo",
        "fund:net_income", "fund:roa", "fund:gross_profitability",
        "fund:accruals", "fund:leverage", "fund:operating_income", "fund:revenue",
        "fund:earnings_quality", "fund:momentum_12_1",
    )})
    panel["sector"] = pd.DataFrame("synthetic_sector", index=index, columns=symbols)
    panel["total_return"] = close.pct_change(fill_method=None)
    panel["price_return"] = close.pct_change(fill_method=None)
    panel["eligible"] = frame(np.ones(shape))
    for months in (1, 3, 6, 12):
        panel[f"return_{months}m"] = frame(rng.normal(.05, .2, shape))
    market_excess = rng.normal(.0005, .01, (len(index), 1))
    panel["market_excess"] = frame(np.repeat(market_excess, len(symbols), axis=1))
    panel["risk_free"] = frame(np.full(shape, .0001))
    panel["cash_dividend"] = frame(np.zeros(shape))
    panel["split_ratio"] = frame(np.ones(shape))
    panel["market_return"] = frame(rng.normal(0, 0.02, shape))
    panel["benchmark_close"] = frame(100 * np.exp(np.cumsum(rng.normal(0, 0.02, shape), axis=0)))
    panel["quote_volume"] = frame(rng.uniform(100, 1000, shape))
    panel["taker_buy_quote_volume"] = panel["quote_volume"] * frame(rng.uniform(0.2, 0.8, shape))
    panel["available_at"] = pd.DataFrame({s: index - pd.Timedelta(hours=1) for s in symbols}, index=index)

    weeks = pd.date_range("2024-01-01 00:05", periods=20, freq="7D", tz="UTC")
    wshape = (len(weeks), len(symbols))
    def weekly(values):
        return pd.DataFrame(values, index=weeks, columns=symbols)
    weekly_panel = {
        "close": weekly(rng.uniform(1, 100, wshape)),
        "flow_7": weekly(rng.uniform(-0.5, 0.5, wshape)),
        "return_7": weekly(rng.uniform(-0.2, 0.2, wshape)),
        "universe_mask": weekly(np.ones(wshape, dtype=bool)),
        "window_end_at": pd.DataFrame({s: weeks.normalize() for s in symbols}, index=weeks),
        "feature_available_at": pd.DataFrame({s: weeks - pd.Timedelta(minutes=1) for s in symbols}, index=weeks),
        "universe_available_at": pd.DataFrame({s: weeks - pd.Timedelta(days=1) for s in symbols}, index=weeks),
    }
    return panel, weekly_panel


def _panel_for_factor(alpha_id, daily, weekly):
    if alpha_id == "core_crypto_residual_taker_flow_7":
        return weekly
    if alpha_id in {"core_sue_monthly", "core_equity_lowvol36m", "core_equity_mom12m", "core_equity_npy24m"}:
        index = pd.date_range("2019-01-31", periods=80, freq="ME")
        columns = daily["close"].columns
        values = np.random.default_rng(519).normal(1, .2, (len(index), len(columns)))
        frame = pd.DataFrame(values, index=index, columns=columns)
        return {"fund:basic_eps_snapshot": frame, "close": frame.abs() + 10,
                "fund:reported_shares": frame.abs() * 1000000,
                "fund:trailing_dividend_yield": frame.abs() / 100}
    return daily


def test_all_core_factors_compute_on_synthetic_contracts(core_panels):
    registry = Registry()
    daily, weekly = core_panels
    for alpha_id in registry.list(zoo="core"):
        panel = _panel_for_factor(alpha_id, daily, weekly)
        result = registry.compute(alpha_id, panel)
        reference = panel[registry.get(alpha_id).meta["columns_required"][0]]
        assert result.index.equals(reference.index), alpha_id
        assert result.columns.equals(reference.columns), alpha_id
        assert result.notna().any().any(), alpha_id


def test_core_missing_dependency_cannot_fabricate_future_values(core_panels):
    """Exercise each declared dependency using its own daily/weekly clock."""
    registry = Registry()
    daily, weekly = core_panels
    for alpha_id in registry.list(zoo="core"):
        panel = _panel_for_factor(alpha_id, daily, weekly)
        meta = registry.get(alpha_id).meta
        deps = meta["columns_required"] + meta["extras_required"]
        gap = 40 if "1M" in meta["frequency"] else 10 if panel is weekly else 300
        symbol = "S4"  # BTC remains available as an explicit market benchmark.
        clean = registry.compute(alpha_id, panel)
        for dep in deps:
            altered = panel.copy()
            altered[dep] = panel[dep].copy()
            if dep == "universe_mask":
                altered[dep] = altered[dep].astype("boolean")
                altered[dep].loc[altered[dep].index[gap], symbol] = pd.NA
            elif dep in {"window_end_at", "feature_available_at", "universe_available_at"}:
                # A selected asset with an unknown clock must be rejected before
                # computation, rather than being silently assigned a timestamp.
                altered[dep].loc[altered[dep].index[gap], symbol] = pd.NaT
                with pytest.raises(RegistryError, match="selected assets|feature availability|universe must"):
                    registry.compute(alpha_id, altered)
                continue
            else:
                altered[dep].loc[altered[dep].index[gap], symbol] = np.nan
            result = registry.compute(alpha_id, altered)
            assert pd.isna(result.loc[result.index[gap], symbol]), (alpha_id, dep)
            after = result[symbol].iloc[gap + 1:].to_numpy(dtype=float)
            expected = clean[symbol].iloc[gap + 1:].to_numpy(dtype=float)
            finite = np.isfinite(after)
            assert np.all(np.isfinite(expected[finite])), (alpha_id, dep)
            np.testing.assert_allclose(after[finite], expected[finite], rtol=1e-9, atol=1e-12,
                                       err_msg=f"{alpha_id} dependency {dep}")


def test_core_input_contract_rejects_misaligned_axes_and_non_frames(core_panels):
    daily, _ = core_panels
    registry = Registry()
    panel = {key: daily[key].copy() for key in ("fund:cfo", "fund:net_income", "fund:total_assets", "available_at")}
    panel["fund:net_income"] = panel["fund:net_income"].iloc[:, ::-1]
    with pytest.raises(RegistryError, match="identical index and columns"):
        registry.compute("core_negaccr", panel)
    panel["fund:net_income"] = daily["fund:net_income"]
    panel["available_at"] = 1
    with pytest.raises(RegistryError, match="must be a DataFrame"):
        registry.compute("core_negaccr", panel)


def test_core_asof_and_utc_gates(core_panels):
    daily, weekly = core_panels
    registry = Registry()
    keys = ("fund:cfo", "fund:net_income", "fund:total_assets", "available_at")
    panel = {key: daily[key].copy() for key in keys}
    index, symbol = panel["available_at"].index[-1], panel["available_at"].columns[0]
    panel["available_at"].loc[index, symbol] = index + pd.Timedelta(seconds=1)
    result = registry.compute("core_negaccr", panel)
    assert pd.isna(result.loc[index, symbol])
    assert np.isfinite(result.iloc[-1, 1])
    invalid_week = {key: frame.copy() for key, frame in weekly.items()}
    for frame in invalid_week.values():
        frame.index = frame.index.tz_localize(None)
    with pytest.raises(RegistryError, match="UTC-aware"):
        registry.compute("core_crypto_residual_taker_flow_7", invalid_week)
    delayed = {key: frame.copy() for key, frame in weekly.items()}
    timestamp, symbol = delayed["close"].index[-1], delayed["close"].columns[0]
    delayed["feature_available_at"].loc[timestamp, symbol] = timestamp + pd.Timedelta(seconds=1)
    with pytest.raises(RegistryError, match="feature availability"):
        registry.compute("core_crypto_residual_taker_flow_7", delayed)
    with pytest.raises(RegistryError, match="complete grid"):
        registry.compute("core_crypto_neg_second_moment_30", {"close": daily["close"].drop(daily["close"].index[25])})
