"""Prepare skewness through the native adapter and Registry, then factor_analysis."""
from argparse import ArgumentParser
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import skew

from common import HERE, ROOT, read, save, sha
from freeze import OLD
from backtest.loaders.monthly_volatility_inputs import lagged_monthly_moments, read_french_daily, session_returns
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors

spec = importlib.util.spec_from_file_location("skewness_diagnostic_helpers", OLD / "prepare.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
bind, frame = shared.bind, shared.frame


def observations(market, paths, cfg, hashes):
    if market == "US":
        close = frame(paths["us_total_return"])
        returns, _ = session_returns(close, market="XNYS")
        receipt = read(paths["us_ff_daily_receipt"])
        french = read_french_daily(bind(hashes, receipt["path"], receipt["sha256"]),
                                   expected_vintage="202609").reindex(close.index)
        dependent = returns.sub(french.RF, axis=0)
        regressors = french[["Mkt-RF", "SMB", "HML"]]
        events = cfg["us_corporate_actions"]
        raw = {}
    else:
        metadata = read(paths["source_hk_metadata"])
        all_close = frame(paths["source_hk_cash_reinvestment"])
        segments = frame(paths["source_hk_segments"])
        closures = read(paths["source_hk_closures"])
        for receipt in closures.values():
            assert receipt["trading_closed"]
            bind(hashes, receipt["path"], receipt["sha256"])
        all_returns, _ = session_returns(all_close, market="XHKG", segments=segments,
                                        verified_closures=list(closures))
        close = all_close[metadata["members"]]
        returns = all_returns[metadata["members"]]
        dependent, regressors = returns.copy(), all_returns[["2800.HK"]]
        events = cfg["hk_corporate_actions"]
        raw = {s: frame(bind(hashes, metadata["native_paths"][s])) for s in close}
    # Mask the complete formation month of an observed legal or processing event.
    dated = [dict(e, date=d, legal_date=d) for e in events
             for d in sorted({e["date"], e.get("legal_date") or e["date"]})]
    actions = shared.event_map(dated, close.index, close.columns)
    periods = dependent.index.to_period("M")
    for symbol, dates in actions.items():
        for date in dates:
            dependent.loc[periods == date.to_period("M"), symbol] = np.nan
    return close, returns, dependent, regressors, actions, raw


def independent_audit(returns, regressors, dates, moments):
    checked = 0
    worst = 0.
    for day in dates:
        mask = returns.index.to_period("M") == day.to_period("M") - 1
        x = regressors.loc[mask].to_numpy()
        if len(x) < 15 or not np.isfinite(x).all():
            continue
        design = np.column_stack([np.ones(len(x)), x])
        if np.linalg.matrix_rank(design) != design.shape[1]:
            continue
        for symbol in returns:
            y = returns.loc[mask, symbol].to_numpy()
            observed = moments["prior_residual_skewness"].at[day, symbol]
            if not np.isfinite(y).all():
                assert pd.isna(observed)
                continue
            residual = y - design @ np.linalg.lstsq(design, y, rcond=None)[0]
            if not np.isfinite(observed):
                assert np.mean((residual-residual.mean())**2) <= 256*np.finfo(float).eps*np.var(y)
                continue
            error = max(abs(skew(residual, bias=True)-observed),
                        abs(skew(y, bias=True)-moments["prior_total_skewness"].at[day, symbol]))
            worst = max(worst, error)
            checked += 1
    assert checked and worst < 1e-10
    return dict(independently_checked_stock_months=checked, max_scipy_lstsq_error=worst)


def main():
    parser = ArgumentParser()
    parser.add_argument("cohort", choices=("US_recent", "HK"))
    args = parser.parse_args()
    out = HERE / "runtime" / f"inputs_{args.cohort}_v1"
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / "protocol.json")
    assert sha(HERE / "protocol.json") == read(HERE / "freeze_receipt.json")["protocol_sha256"]
    hashes = {}
    paths = {key: bind(hashes, r["path"], r["sha256"]) for key, r in protocol["inputs"].items()}
    rules = protocol["cohorts"][args.cohort]
    market = rules["market"]
    item = read(paths[args.cohort])["markets"][market]
    cfg = read(bind(hashes, item["base_config"], item["base_config_sha256"]))
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    baseline = frame(bind(hashes, item["scores"]["baseline"]["path"], item["scores"]["baseline"]["sha256"]))
    close, daily, dependent, regressors, actions, raw = observations(market, paths, cfg, hashes)
    moments, coverage = lagged_monthly_moments(dependent, regressors, dates, include_skewness=True)
    default, default_coverage = lagged_monthly_moments(dependent, regressors, dates)
    assert coverage == default_coverage
    for key in default:
        pd.testing.assert_frame_equal(default[key], moments[key], check_exact=True)
    audited = independent_audit(dependent, regressors, dates, moments)
    registry = Registry()
    assert registry.health()["failed"] == 0
    ids = [protocol["factor"]["id"], protocol["factor"]["control_id"]]
    panel = dict(moments, close=close.reindex(dates))
    residual, total = [registry.compute(id_, panel) for id_ in ids]
    pivot = dates[len(dates)//2]
    modified_y, modified_x = dependent.copy(), regressors.copy()
    modified_y.loc[modified_y.index > pivot] *= -7
    modified_x.loc[modified_x.index > pivot] *= 3
    alternate, _ = lagged_monthly_moments(modified_y, modified_x, dates, include_skewness=True)
    for key in moments:
        pd.testing.assert_frame_equal(moments[key].loc[:pivot], alternate[key].loc[:pivot], check_exact=True)
    common = baseline.notna() & residual.notna() & total.notna()
    assert common.sum(axis=1).min() >= max(5, rules["top_k"])
    base = baseline.where(common).rank(axis=1, pct=True)
    scores = dict(baseline=base, raw_residual_skew=residual.where(common), raw_total_skew=total.where(common))
    for policy, factor in (("residual_skew_blend", residual), ("total_skew_blend", total)):
        scores[policy] = combine_factors({"base": base, "skew": factor.where(common).rank(axis=1, pct=True)},
            method="explicit", weights={"base": .75, "skew": .25}, standardize=False).composite.where(common)
    labels, censored = shared.future_labels(market, close, daily, actions, raw, cfg, dates)
    labels = {key: (value.where(common), ends) for key, (value, ends) in labels.items()}
    receipts = shared.run_factor_analysis(out, scores, labels, dates, pd.Timestamp(rules["replay_split"]))
    assert len(receipts) == 30
    # Dedup uses existing second-moment risk factors on exactly these observations.
    competitors = {"low_residual_vol": registry.compute("core_equity_residual_volatility_monthly", panel),
                   "low_total_vol": registry.compute("core_equity_total_volatility_monthly", panel),
                   "baseline": base}
    dedup = {}
    for name, score in (("raw_residual_skew", residual), ("raw_total_skew", total)):
        dedup[name] = {}
        x = score.where(common).rank(axis=1, pct=True)
        for other, values in competitors.items():
            y = values.where(common).rank(axis=1, pct=True)
            correlations = x.corrwith(y, axis=1)
            pooled = x.stack().corr(y.stack())
            dedup[name][other] = dict(pooled_rank_correlation=float(pooled),
                                     mean_cross_section_correlation=float(correlations.mean()))
            assert abs(pooled) < .99, (name, other, pooled)
    files = {}
    for name, score in scores.items():
        file = out / f"{name}.csv"
        score.to_csv(file, index_label="date")
        bind(hashes, file)
        if name in rules["policies"]:
            files[name] = dict(path=str(file), sha256=sha(file))
    item["scores"] = files
    for key in ("budget_path", "budget_sha256"):
        item.pop(key, None)
    save(out / "factor_receipts.json", receipts)
    save(out / "input_review.json", dict(cohort=args.cohort, decisions=len(dates),
        base_cells=int(baseline.notna().sum().sum()), common_cells=int(common.sum().sum()),
        min_names=int(common.sum(axis=1).min()), max_names=int(common.sum(axis=1).max()),
        formula_audit=audited, coverage=coverage, dedup=dedup, future_perturbation_invariant=True,
        default_variance_output_exact_parity=True))
    save(out / "censored_labels.json", censored)
    for file in (HERE / "protocol.json", HERE / "freeze_receipt.json", Path(__file__), Path(shared.__file__),
                 ROOT / "agent/backtest/loaders/monthly_volatility_inputs.py",
                 ROOT / "agent/src/factors/registry.py", ROOT / "agent/src/quantlib/combination.py",
                 ROOT / "agent/src/tools/factor_analysis_tool.py",
                 ROOT / "agent/src/factors/zoo/core/equity_neg_resid_skew_monthly.py",
                 ROOT / "agent/src/factors/zoo/core/equity_neg_total_skew_monthly.py"):
        bind(hashes, file)
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(out / "prepared.json", dict(cohort=args.cohort, protocol_sha256=sha(HERE / "protocol.json"),
        markets={market: item}, source_and_input_hashes=hashes))
    print("PREPARED_SKEWNESS", args.cohort, len(receipts), int(common.sum().sum()), audited, flush=True)


if __name__ == "__main__":
    main()
