"""Integration checks for the restored, historically classified core zoo."""

import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry, RegistryError


def test_core_registry_inventory_and_research_stages():
    registry = Registry()
    core = registry.list(zoo="core")
    assert len(core) == 121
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
    assert len(stages["research"]) == 112
    assert 'core_equity_neg_ar2_spread_month' in stages['research']
    assert 'core_neg_ppe_inventory_investment_1y' in stages['research']
    assert 'core_alpha013_exact_rank_cov' in stages['research']
    assert 'core_rd_capital_small_proxy' in stages['research']
    assert 'core_source_gross_profitability' in stages['research']
    assert 'core_announcement_return_sum' in stages['research']
    assert 'core_quarterly_tax_change_assets' in stages['research']
    assert 'core_medium_run_reversal_18_13' in stages['research']
    assert 'core_annual_return_on_common_equity' in stages['research']
    assert 'core_neg_common_equity_growth_1y' in stages['research']
    assert {'core_neg_log_reported_market_proxy','core_neg_log_nominal_price'} <= stages['research']
    assert 'core_annual_sales_market_proxy' in stages['research']
    assert 'core_industry_leader_return' in stages['research']
    assert 'core_earnings_event_volume' in stages['research']
    assert 'core_sales_growth_inventory_growth' in stages['research']
    assert 'core_neg_monthly_volume_sd36' in stages['research']
    assert 'core_neg_share_issuance_1y' in stages['research']
    assert 'core_neg_earnings_uncertainty' in stages['research']
    assert 'core_cs_highlow_spread_month' in stages['research']
    assert 'core_neg_dollar_volume_lag2' in stages['research']
    assert 'core_parent_continuing_income_streak' in stages['research']
    assert 'core_sales_growth_overhead_growth' in stages['research']
    assert 'core_market_leverage_proxy' in stages['research']
    assert 'core_cash_productivity_market_proxy' in stages['research']
    assert 'core_neg_capex_growth_2y' in stages['research']
    assert 'core_equity_neg_vix_beta_20' in stages['research']
    assert 'core_equity_overnight_month' in stages['research']
    assert 'core_offseason_reversal_2_5y' in stages['research']
    assert 'core_annual_rd_market_proxy' in stages['research']
    assert 'core_pca_price_residual_reversal' in stages['research']
    assert 'core_lead_lag_cluster_signal' in stages['research']
    assert 'core_neg_inventory_change_assets' in stages['research']
    assert 'core_neg_monthly_volume_trend' in stages['research']
    assert 'core_source_momrev_monthly' in stages['research']
    assert 'core_chart_up_probability_20' in stages['research']
    assert 'core_earnings_tone_change' in stages['research']
    assert 'core_neg_finra_short_ratio_21' in stages['research']
    assert 'core_earnings_text_tone' in stages['research']
    assert 'core_neg_nt_notification_presence' in stages['research']
    assert 'core_operating_cost_to_assets' in stages['research']
    assert 'core_macro_state_interaction' in stages['research']
    assert {'core_source_momentum_200', 'core_source_ema_rsi3_reversion'} <= stages['research']
    assert 'core_sec_drift_revenue_surprise' in stages['research']
    assert 'core_weighted_completed_response' in stages['research']
    assert {'core_source_ema_rsi2_reversion','core_source_cum_ema_rsi2_reversion'} <= stages['research']
    assert 'core_completed_window_excess_return' in stages['research']
    assert {'core_neg_daily_name_coverage','core_daily_name_document_tone'}<=stages['research']
    assert {'core_high_share_volume_momentum','core_lagged_monthly_momentum_decile'}<=stages['research']
    assert {"core_equity_neg_edge_spread_21", "core_equity_neg_edge_spread_63"} <= stages["research"]
    assert "core_equity_neg_coskewness_12m" in stages["research"]
    assert "core_equity_price_delay" in stages["research"]
    assert {"core_equity_neg_resid_skew_monthly", "core_equity_neg_total_skew_monthly"} <= stages["research"]
    assert "core_sec_industry_momentum_5m" in stages["research"]
    assert "core_ff3_residual_momentum_36_11" in stages["research"]
    assert "core_equity_amihud_22" in stages["research"]
    assert "core_equity_intraday_momentum_252_21" in stages["research"]
    assert "core_equity_adx_14" in stages["research"]
    assert {"core_equity_neg_max_return_7", "core_equity_neg_salience_30"} <= stages["research"]
    assert "core_benchmark_relative_strength_30" in stages["research"]
    assert {"core_equity_reversal_5", "core_equity_momentum_63_5"} <= stages["research"]
    assert {"core_recent_momentum_126_21", "core_momentum_acceleration_231_21"} <= stages["research"]
    assert {"core_earnings_common_rank", "core_momentum_common_rank",
            "core_equity_max_month", "core_equity_fip_id", "core_equity_fip_pret",
            "core_sue_monthly", "core_equity_lowvol36m", "core_equity_mom12m",
            "core_equity_npy24m", "core_intermediate_momentum_12_7", "core_same_calendar_month_momentum", "core_filing_response_excess_return"} <= stages["research"]


def test_recent_momentum_and_acceleration_use_lagged_session_endpoints():
    index = pd.date_range("2023-01-01", periods=300, freq="B")
    steps = np.arange(len(index), dtype=float)
    close = pd.DataFrame({"STOCK": np.exp(steps**2 / 100_000)}, index=index)
    registry = Registry()
    recent = registry.compute("core_recent_momentum_126_21", {"close": close})
    acceleration = registry.compute("core_momentum_acceleration_231_21", {"close": close})
    current, midpoint, earlier = (close.iloc[-1 - lag, 0] for lag in (21, 126, 231))
    assert recent.iloc[-1, 0] == pytest.approx(current / midpoint - 1)
    assert acceleration.iloc[-1, 0] == pytest.approx(np.log(current / midpoint) - np.log(midpoint / earlier))
    assert recent.iloc[:126, 0].isna().all()
    assert acceleration.iloc[:231, 0].isna().all()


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
    panel = {"close": close, "nominal_close": close.copy(), "volume": frame(rng.uniform(100, 1000, shape))}
    panel["high"] = close * 1.02
    panel["low"] = close * 0.98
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
    panel["finra_total_volume"] = frame(rng.uniform(100, 10000, shape))
    panel["finra_short_volume"] = panel["finra_total_volume"] * frame(rng.uniform(.1,.9,shape))
    panel["open"] = close / 1.001
    panel["split_ratio"] = frame(np.ones(shape))
    panel["market_return"] = frame(rng.normal(0, 0.02, shape))
    panel["benchmark_close"] = frame(100 * np.exp(np.cumsum(rng.normal(0, 0.02, shape), axis=0)))
    panel["event_stock_start"] = close.shift(3)
    panel["event_benchmark_start"] = panel["benchmark_close"].shift(3)
    panel["event_benchmark_end"] = panel["benchmark_close"]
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
    if alpha_id == 'core_rd_capital_small_proxy':
        values={('fund:rdcap_rd'+('_lag'+str(lag)+'m'if lag else '')):daily['close']*0+1. for lag in [0,12,24,36,48]}
        values['fund:rdcap_assets']=daily['close']*0+100.
        cap=daily['close']*0
        for i,column in enumerate(cap.columns):cap[column]=float(i+1)
        values['fund:rdcap_market_proxy']=cap
        return values
    if alpha_id == 'core_source_gross_profitability':
        return {'fund:gp_sales':daily['close']*0+200.,'fund:gp_cogs':daily['close']*0+100.,
                'fund:gp_assets':daily['close']*0+300.,'gp_source_sic':daily['close']*0+3571.}
    if alpha_id == 'core_announcement_return_sum':
        return dict(close=daily['close'], announcement_stock_return_sum=daily['close']*0+.10,
                    announcement_market_return_sum=daily['close']*0+.04)
    if alpha_id == 'core_neg_share_issuance_1y':
        return {'fund:share_issue_older': daily['close']*0+100., 'fund:share_issue_newer':daily['close']*0+95.}
    if alpha_id == 'core_industry_leader_return':
        index=pd.date_range('2010-01-31',periods=60,freq='ME')
        frame=pd.DataFrame(np.tile(np.arange(1,len(daily['close'].columns)+1),(60,1)),index=index,columns=daily['close'].columns,dtype=float)
        return dict(close=frame*0+100.,monthly_price_return=frame/100.,
                    industry_ff48=frame*0+1.,market_value_proxy=frame*1e9)
    if alpha_id == 'core_earnings_event_volume':
        return dict(close=daily['close'], event_share_volume_mean=daily['close']*0+150.,
                    reference_share_volume_mean=daily['close']*0+100.)
    if alpha_id == 'core_neg_earnings_uncertainty':
        return dict(close=daily['close'], earnings_uncertainty_fraction=daily['close'] * 0 + .01)
    if alpha_id == 'core_cs_highlow_spread_month':
        return {'close':daily['close'],'cs_highlow_spread_month':daily['close']*0+.01}
    if alpha_id == 'core_equity_neg_ar2_spread_month':
        return {'close':daily['close'],'ar2_highlowclose_spread_month':daily['close']*0+.01}
    if alpha_id == 'core_neg_dollar_volume_lag2':
        return {'close':daily['close'],'monthly_dollar_volume_lag2':daily['close']*10000}
    if alpha_id == 'core_parent_continuing_income_streak':
        frame = daily['close'] * 0
        return {'fund:parent_continuing_income' + ('' if lag == 0 else f'_lag{lag}m'):
                frame + 100. - lag for lag in range(0, 37, 3)}
    if alpha_id == 'core_sales_growth_inventory_growth':
        frame=daily['close']*0
        return {'fund:'+k:frame+v for k,v in [('annual_sales',150.),('annual_sales_lag12m',100.),
                ('annual_sales_lag24m',80.),('annual_inventory',70.),('annual_inventory_lag12m',50.),('annual_inventory_lag24m',40.)]}
    if alpha_id == 'core_neg_ppe_inventory_investment_1y':
        return {'fund:investment_'+k:daily['close']*0+v for k,v in [
                ('gross_ppe',120.),('gross_ppe_lag12m',100.),('inventory',30.),
                ('inventory_lag12m',20.),('assets_lag12m',500.)]}
    if alpha_id == 'core_sales_growth_overhead_growth':
        frame=daily['close']*0
        return {'fund:'+k:frame+v for k,v in [('annual_sales',150.),('annual_sales_lag12m',100.),
                ('annual_sales_lag24m',80.),('annual_sga',70.),('annual_sga_lag12m',50.),('annual_sga_lag24m',40.)]}
    if alpha_id == 'core_market_leverage_proxy':
        return {'fund:annual_total_liabilities':daily['close']*0+400.,
                'fund:reported_market_proxy':daily['close']*0+1000.}
    if alpha_id == 'core_cash_productivity_market_proxy':
        frame=daily['close']*0
        return {'fund:annual_total_assets':frame+1000.,
                'fund:annual_cash_shortterm_investments':frame+100.,
                'fund:reported_market_proxy':frame+2000.}
    if alpha_id == 'core_neg_capex_growth_2y':
        return {'fund:annual_reported_capex':daily['close']*0+100.,
                'fund:reported_capex_lag2y':daily['close']*0+50.}
    if alpha_id == 'core_equity_neg_vix_beta_20':
        frame=daily['close']
        return dict(close=frame,lagged_vix_beta=frame.pct_change(fill_method=None),
                    selection_eligible=frame.notna())
    if alpha_id == 'core_equity_overnight_month':
        frame=daily['close']
        return dict(close=frame,overnight_monthly_return=frame.pct_change(fill_method=None),
                    selection_eligible=frame.notna())
    if alpha_id == 'core_offseason_reversal_2_5y':
        index=pd.date_range('2010-01-31',periods=140,freq='ME')
        values=np.random.default_rng(811).normal(.01,.03,(140,len(daily['close'].columns)))
        frame=pd.DataFrame(values,index=index,columns=daily['close'].columns)
        return dict(close=frame*0+100.,offseason_monthly_return=frame,
                    offseason_identity_clear=frame.notna(),selection_eligible=frame.notna())
    if alpha_id == 'core_annual_rd_market_proxy':
        return {'fund:annual_rd':daily['close']*0+10.,'fund:reported_market_proxy':daily['close']*0+1000.}
    if alpha_id == 'core_annual_sales_market_proxy':
        return {'fund:annual_sales':daily['close']*0+100.,'fund:reported_market_proxy':daily['close']*0+1000.}
    if alpha_id == 'core_neg_log_reported_market_proxy':
        return {'fund:reported_market_proxy':daily['close']*1000.}
    if alpha_id == 'core_quarterly_tax_change_assets':
        return {'fund:quarter_tax_current':daily['close']*0+120.,
                'fund:quarter_tax_lag12m':daily['close']*0+100.,
                'fund:annual_assets_lag12m':daily['close']*0+1000.}
    if alpha_id == 'core_medium_run_reversal_18_13':
        result = {'close': daily['close'], 'selection_eligible': daily['close'].notna()}
        result.update({f'reversal_month_lag{lag}': daily['close']*0+.01 for lag in range(13,19)})
        return result
    if alpha_id == 'core_annual_return_on_common_equity':
        return {'fund:annual_parent_net_income': daily['close']*0+20.,
                'fund:conditional_common_equity': daily['close']*0+100.}
    if alpha_id == 'core_neg_common_equity_growth_1y':
        return {'fund:conditional_common_equity':daily['close']*0+120.,
                'fund:conditional_common_equity_lag12m':daily['close']*0+100.}
    if alpha_id == 'core_pca_price_residual_reversal':
        return {'close':daily['close'],'pca_price_residual_zscore':daily['close'].pct_change(fill_method=None)}
    if alpha_id == 'core_lead_lag_cluster_signal':
        return {'close':daily['close'], 'lead_lag_cluster_signal':daily['close']*0}
    if alpha_id == 'core_neg_inventory_change_assets':
        return {'fund:' + k: daily['close'] * 0 + v for k, v in [
            ('annual_inventory', 20.), ('previous_annual_inventory', 10.),
            ('annual_assets', 100.), ('previous_annual_assets', 80.)]}
    if alpha_id in {'core_neg_monthly_volume_trend','core_neg_monthly_volume_sd36'}:
        index = pd.date_range('2010-01-31', periods=140, freq='ME')
        values = np.random.default_rng(761).uniform(100, 1000, (140, len(daily['close'].columns)))
        frame = pd.DataFrame(values, index=index, columns=daily['close'].columns)
        return dict(volume=frame, selection_eligible=frame.notna())
    if alpha_id == 'core_source_momrev_monthly':
        f = daily['close'].iloc[::5]
        return dict(close=f, momrev_short_momentum=f, momrev_old_momentum=-f,
                    selection_eligible=f.notna())
    if alpha_id == 'core_neg_nt_notification_presence':
        return {'close':daily['close'], 'nt_notification_presence':daily['close']*0}
    if alpha_id == 'core_chart_up_probability_20':
        return {'close':daily['close'],'chart_up_probability_20':daily['close']*0+.5}
    if alpha_id == 'core_earnings_tone_change':
        return {'close':daily['close'], 'current_earnings_tone':daily['close']*0+.2,
                'previous_earnings_tone':daily['close']*0-.1}
    if alpha_id == 'core_earnings_text_tone':
        return {'close':daily['close'], 'earnings_text_tone':daily['close']*0}
    if alpha_id == 'core_operating_cost_to_assets':
        return {'fund:operating_cost_'+k:daily['close']*0+v for k,v in [('cogs',40.),('sga',10.),('assets',100.)]}
    if alpha_id == 'core_macro_state_interaction':
        return dict(close=daily['close'],ranked_stock_characteristic=daily['close']*0+.3,admitted_macro_state=daily['close']*0+.2)
    if alpha_id in {'core_source_momentum_200', 'core_source_ema_rsi3_reversion'}:
        return dict(close=daily['close'], source_momentum200=daily['close']*0+.001, source_rsi3=daily['close']*0+20)
    if alpha_id == 'core_sec_drift_revenue_surprise':
        index=pd.date_range('2010-01-31',periods=120,freq='ME')
        values=np.arange(120.)[:,None]**2+np.arange(120.)[:,None]**3/300
        return {'fund:quarter_revenue_per_basic_share':pd.DataFrame(np.repeat(values,daily['close'].shape[1],axis=1),index=index,columns=daily['close'].columns)}
    if alpha_id == 'core_weighted_completed_response':
        f=daily['close']
        return dict(close=f,event_weighted_response_sum=f*0+.02,event_weight_sum=f*0+.2,event_complete_windows=f*0+3)
    if alpha_id in {'core_source_ema_rsi2_reversion','core_source_cum_ema_rsi2_reversion'}:
        return dict(close=daily['close'],source_rsi2=daily['close']*0+20,source_previous_rsi2=daily['close']*0+10)
    if alpha_id in {'core_high_share_volume_momentum','core_lagged_monthly_momentum_decile'}:
        end=daily['close'];start=end.div(np.linspace(1.,2.,end.shape[1]),axis=1);volume=end.copy()
        return dict(close=end,lagged_month_close=end,lagged_six_month_close=start,mean_monthly_share_volume=volume,complete_observed_months=end*0+30,selection_eligible=end.notna())
    if alpha_id == 'core_equity_trend_forecast':
        result = dict(close=daily['close'])
        for length in (3,5,10,20,50,100,200,400,600,800,1000):
            result[f'trend_ma_{length}'] = daily['close']*0+1.
            result[f'trend_beta_{length}'] = daily['close']*0+.01
        return result
    if alpha_id == 'core_sec_insider_buyer_count':
        return dict(close=daily['close'],admitted_insider_buyers=daily['close']*0+2)
    if alpha_id in {'core_neg_daily_name_coverage','core_daily_name_document_tone'}:
        return dict(close=daily['close'],daily_nameset_count=daily['close']*0+2,daily_nameset_tone_sum=daily['close']*0+4)
    if alpha_id=='core_completed_window_excess_return':
        return dict(close=daily['close'],window_stock_start=daily['close'].shift(4),window_benchmark_start=daily['close']*0+100,window_benchmark_end=daily['close']*0+101)
    if alpha_id in {"core_equity_neg_edge_spread_21", "core_equity_neg_edge_spread_63"}:
        window=21 if alpha_id.endswith('_21') else 63
        return {'close':daily['close'],f'estimated_edge_spread_{window}':daily['close']*0+.01}
    if alpha_id == "core_equity_neg_coskewness_12m":
        f=daily['close']
        return dict(close=f,coskew_cross=f*0+.000001,coskew_stock_second=f*0+.0001,coskew_market_second=f*0+.0001)
    if alpha_id == "core_equity_price_delay":
        return {"close":daily['close'],"delay_r2_restricted":daily['close']*0+.2,
                "delay_r2_full":daily['close']*0+.5}
    if alpha_id in {"core_equity_neg_resid_skew_monthly", "core_equity_neg_total_skew_monthly"}:
        values = daily["close"].iloc[::5]
        return {"close": values, "prior_residual_skewness": values / 100 - 1,
                "prior_total_skewness": values / 50 - 1}
    if alpha_id in {"core_equity_operating_cash_yield", "core_equity_free_cash_yield"}:
        frame = daily["close"].iloc[::5]
        return {"fund:annual_operating_cash_flow": frame * 1e6,
                "fund:annual_cash_capex": frame * .2e6,
                "fund:reported_market_value": frame * 10e6}
    if alpha_id in {"core_equity_low_downside_rms_63", "core_equity_low_return_rms_63"}:
        return dict(daily, session_return=daily["close"].pct_change(fill_method=None))
    if alpha_id in {"core_equity_residual_volatility_monthly", "core_equity_total_volatility_monthly"}:
        index = pd.date_range("2019-01-31", periods=80, freq="ME")
        columns = daily["close"].columns
        variance = pd.DataFrame(0.04, index=index, columns=columns)
        return {"close": variance * 100, "prior_total_variance": variance,
                "prior_explained_variance": variance / 4}
    if alpha_id == "core_sec_industry_momentum_5m":
        index = pd.date_range("2019-01-31", periods=80, freq="ME")
        columns = daily["close"].columns
        rng = np.random.default_rng(701)
        shape = len(index), len(columns)
        codes = np.broadcast_to(np.array([35]*6+[60]*6), shape).copy()
        return {"close": pd.DataFrame(100., index=index, columns=columns),
                "monthly_total_return": pd.DataFrame(rng.normal(.01,.03,shape),index=index,columns=columns),
                "industry_code": pd.DataFrame(codes,index=index,columns=columns),
                "market_value_proxy": pd.DataFrame(rng.uniform(1,10,shape)*1e9,index=index,columns=columns)}
    if alpha_id == "core_ff3_residual_momentum_36_11":
        index = pd.date_range("2019-01-31", periods=80, freq="ME")
        columns = daily["close"].columns
        rng = np.random.default_rng(653)
        shape = len(index), len(columns)
        return {"close": pd.DataFrame(100., index=index, columns=columns),
                **{name: pd.DataFrame(rng.normal(0, .04, shape), index=index, columns=columns)
                   for name in ["prior_month_excess_return", "prior_month_mktrf", "prior_month_smb", "prior_month_hml"]}}
    if alpha_id == "core_crypto_residual_taker_flow_7":
        return weekly
    if alpha_id in {"core_sec_drift_eps_surprise", "core_sue_monthly", "core_equity_lowvol36m", "core_equity_mom12m", "core_equity_npy24m"}:
        index = pd.date_range("2019-01-31", periods=140 if alpha_id=="core_sec_drift_eps_surprise" else 80, freq="ME")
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
            if dep == "selection_eligible":
                altered[dep]=altered[dep].astype("boolean")
                altered[dep].loc[altered[dep].index[gap],symbol]=pd.NA
                with pytest.raises(RegistryError,match="Boolean as-of eligibility"):
                    registry.compute(alpha_id,altered)
                continue
            if dep == 'offseason_identity_clear':
                altered[dep]=altered[dep].astype('boolean')
                altered[dep].loc[altered[dep].index[gap],symbol]=pd.NA
                with pytest.raises(RegistryError,match='Boolean as-of identity clearance'):
                    registry.compute(alpha_id,altered)
                continue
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
            if alpha_id == 'core_neg_monthly_volume_sd36':
                # Source skip-missing SD can be finite at the current gap but
                # differs until the changed observation exits its36month window.
                assert pd.notna(result.loc[result.index[gap],symbol])
                pd.testing.assert_frame_equal(result.iloc[:gap],clean.iloc[:gap],check_exact=True)
                pd.testing.assert_frame_equal(result.iloc[gap+36:],clean.iloc[gap+36:],check_exact=True)
                continue
            if dep in meta.get('nullable_columns', []):
                assert pd.notna(result.loc[result.index[gap], symbol]), (alpha_id, dep)
                pd.testing.assert_frame_equal(result.iloc[:gap], clean.iloc[:gap], check_exact=True)
                pd.testing.assert_frame_equal(result.iloc[gap+1:], clean.iloc[gap+1:], check_exact=True)
                continue
            assert pd.isna(result.loc[result.index[gap], symbol]), (alpha_id, dep)
            if alpha_id == 'core_offseason_reversal_2_5y':
                pd.testing.assert_frame_equal(result.iloc[:gap],clean.iloc[:gap],check_exact=True)
                pd.testing.assert_frame_equal(result.iloc[gap+59:],clean.iloc[gap+59:],check_exact=True)
                continue
            if alpha_id == 'core_neg_monthly_volume_trend':
                # One missing volume changes a60-month OLS window and can
                # affect current cross-sectional trim boundaries until expiry.
                pd.testing.assert_frame_equal(result.iloc[:gap], clean.iloc[:gap], check_exact=True)
                pd.testing.assert_frame_equal(result.iloc[gap + 60:], clean.iloc[gap + 60:], check_exact=True)
                continue
            if alpha_id in {"core_sec_drift_eps_surprise", "core_sec_drift_revenue_surprise"}:
                # Pinned skip-missing drift/SD can retain a finite but changed
                # estimate for up to60months;it must recover after that support.
                pd.testing.assert_frame_equal(result.iloc[:gap],clean.iloc[:gap],check_exact=True)
                assert len(result)>gap+61
                pd.testing.assert_frame_equal(result.iloc[gap+61:],clean.iloc[gap+61:],check_exact=True)
                continue
            if alpha_id == "core_sec_industry_momentum_5m":
                # A missing peer return changes the finite group estimate over
                # its five subsequent lag windows. The own-symbol recovery
                # equality invariant for scalar factors does not apply there.
                # Registry still masks the recipient's current missing input.
                pd.testing.assert_frame_equal(result.iloc[:gap], clean.iloc[:gap])
                recovered = gap + (6 if dep == "monthly_total_return" else 1)
                pd.testing.assert_frame_equal(result.iloc[recovered:], clean.iloc[recovered:])
                continue
            if alpha_id in {"core_equity_adx_14", "core_equity_directional_balance_14"}:
                # Recursive Wilder state deliberately restarts after a missing
                # venue session. Its recovered state need not equal the path
                # that observed that session; independent TA-Lib fixtures cover
                # numerical values before and after an explicitly reset gap.
                pd.testing.assert_series_equal(result[symbol].iloc[:gap], clean[symbol].iloc[:gap])
                warmup = 28 if alpha_id == "core_equity_adx_14" else 15
                assert result[symbol].iloc[gap:gap + warmup].isna().all()
                continue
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
