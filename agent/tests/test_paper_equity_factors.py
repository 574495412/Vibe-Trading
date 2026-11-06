import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry
from src.factors.zoo.core.equity_fip_id import formation


def test_month_max_resets_and_missing_is_not_zero():
    dates = pd.to_datetime(["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-02"])
    r = pd.DataFrame({"A": [0.03, 0.02, 0.01, 0.02], "B": [0.03, np.nan, -0.02, -0.01]}, index=dates)
    p = {"close": pd.DataFrame(100.0, index=dates, columns=r.columns), "total_return": r}
    f = Registry().compute("core_equity_max_month", p)
    assert list(f.A) == [-0.03, -0.03, -0.01, -0.02]
    assert np.isnan(f.B.iloc[1]) and f.B.iloc[2] == 0.02
    p["total_return"].iloc[-1, 0] = 0.5
    g = Registry().compute("core_equity_max_month", p)
    pd.testing.assert_frame_equal(f.iloc[:-1], g.iloc[:-1])


def test_fip_calendar_window_skip_and_zero_days_denominator():
    dates = pd.bdate_range("2022-01-03", "2023-03-31")
    returns = pd.DataFrame(0.001, index=dates, columns=["A", "B", "C"])
    returns.loc[returns.index.month == 12, "A"] = 0
    returns["B"] = 0
    returns.loc["2023-03-01":, "A"] = -0.99
    returns.loc["2022-04-01", "C"] = np.nan
    p = {"close": returns * 0 + 100, "total_return": returns}
    pret, info = formation(p)
    window = returns.loc["2022-03-01":"2023-02-28", "A"]
    assert info.loc["2023-03-01", "A"] == pytest.approx(-float((window > 0).sum()) / len(window))
    assert pret.loc["2023-03-01", "A"] == pytest.approx(float((1 + window).prod() - 1))
    assert info.loc["2023-03-31", "A"] == info.loc["2023-03-01", "A"]
    assert np.isnan(info.loc["2023-03-01", "B"])
    assert np.isnan(info.loc["2023-03-01", "C"])
    cut = {k: v.loc[:"2023-03-01"] for k, v in p.items()}
    pd.testing.assert_frame_equal(formation(cut)[1], info.loc[:"2023-03-01"])


def test_native_signal_issuer_budget_and_conditional_winners():
    import importlib.util
    from pathlib import Path

    source = Path(__file__).parents[1] / "research/paper_factor_rd_20261106_v1/signal_template.py"
    spec = importlib.util.spec_from_file_location("paper_signal_fixture", source)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dates = pd.bdate_range("2023-01-02", periods=3)
    data = {
        f"S{i}": pd.DataFrame({"issuer_key": i + 1, "paper_score": 50 - i, "paper_pret": i, "eligible": 1}, index=dates)
        for i in range(50)
    }
    data["S0B"] = data["S0"].copy()
    out = mod.SignalEngine().generate(data)
    assert out["S0"].iloc[0] == out["S0B"].iloc[0] == 0.025
    assert sum(s.iloc[0] for s in out.values()) == pytest.approx(1)
    mod.MODE = "FIP_CONT"
    out = mod.SignalEngine().generate(data)
    assert out["S0"].iloc[0] == 0 and out["S40"].iloc[0] == 0.05
    assert sum(s.iloc[0] for s in out.values()) == pytest.approx(0.5)


def test_ended_quote_series_cannot_remain_in_winner_pool():
    import importlib.util
    from pathlib import Path

    source = Path(__file__).parents[1] / "research/paper_factor_rd_20261106_v1/signal_template.py"
    spec = importlib.util.spec_from_file_location("paper_signal_ended_fixture", source)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.MODE = "FIP_CONT"
    dates = pd.bdate_range("2023-01-02", periods=3)
    data = {
        f"S{i}": pd.DataFrame({"issuer_key": i + 1, "paper_score": i, "paper_pret": i, "eligible": 1}, index=dates)
        for i in range(10)
    }
    data["ENDED"] = pd.DataFrame({"issuer_key": 100, "paper_score": 100, "paper_pret": 100, "eligible": 1}, index=dates[:1])
    out = mod.SignalEngine().generate(data)
    # After quotes end, only two of ten current issuers are PRET winners.
    assert out["S7"].iloc[-1] == 0
    assert out["S8"].iloc[-1] == out["S9"].iloc[-1] == .05
    # Causality: removing the future must not change earlier targets.
    prefix = mod.SignalEngine().generate({s: df.iloc[:1] for s, df in data.items()})
    for symbol in data:
        assert prefix[symbol].iloc[0] == out[symbol].iloc[0]
