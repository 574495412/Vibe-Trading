"""Prepare complete market sessions, matched scores and native diagnostics."""
from argparse import ArgumentParser
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from freeze import OLD
from backtest.loaders.monthly_volatility_inputs import session_returns
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors

spec = importlib.util.spec_from_file_location("shared_equity_preparation", OLD / "prepare.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
bind, frame = shared.bind, shared.frame


def market_inputs(market, paths, cfg, early_events, hashes):
    if market == "US":
        close = frame(paths["us_total_return"])
        returns, _ = session_returns(close, market="XNYS")
        events = early_events + cfg["us_corporate_actions"]
        raw = {}
    else:
        metadata = read(paths["source_hk_metadata"])
        close = frame(paths["source_hk_cash_reinvestment"])[metadata["members"]]
        segments = frame(paths["source_hk_segments"])[metadata["members"]]
        closures = read(paths["source_hk_closures"])
        for receipt in closures.values():
            assert receipt["trading_closed"]
            bind(hashes, receipt["path"], receipt["sha256"])
        returns, _ = session_returns(close, market="XHKG", segments=segments, verified_closures=list(closures))
        events = cfg["hk_corporate_actions"]
        raw = {symbol: frame(bind(hashes, metadata["native_paths"][symbol])) for symbol in close}
    # Mask each observed nonordinary date and an independently supplied legal date.
    dated_events = [dict(event, date=date, legal_date=date) for event in events
                    for date in sorted({event["date"], event.get("legal_date") or event["date"]})]
    actions = shared.event_map(dated_events, close.index, close.columns)
    for symbol, dates in actions.items():
        returns.loc[sorted(dates), symbol] = np.nan
    return close, returns, actions, raw


def base_scores(item, columns, dates, field, hashes):
    bridge = bind(hashes, item["bridge"], item["bridge_sha256"])
    sources = yaml.safe_load(bridge.read_text())["sources"]
    base = pd.DataFrame(np.nan, index=dates, columns=columns)
    for row in sources:
        symbol = row["symbol"]
        path = bind(hashes, row["path"], item["input_hashes"][row["path"]])
        if symbol in base:
            base[symbol] = frame(path, usecols=["date", field])[field].reindex(dates)
    return base


def audit_factors(returns, downside, total, dates, window):
    scalar_checked = missing = 0
    for day in dates:
        position = returns.index.get_loc(day)
        values = returns.iloc[position-window+1:position+1].to_numpy()
        assert len(values) == window
        observed = np.isfinite(values).all(axis=0)
        actual_down = downside.loc[day].to_numpy()
        actual_total = total.loc[day].to_numpy()
        assert np.array_equal(observed, np.isfinite(actual_down))
        assert np.array_equal(observed, np.isfinite(actual_total))
        assert np.allclose(actual_down[observed], -np.sqrt(np.mean(np.minimum(values[:, observed], 0)**2, axis=0)),
                           rtol=1e-12, atol=1e-12)
        assert np.allclose(actual_total[observed], -np.sqrt(np.mean(values[:, observed]**2, axis=0)),
                           rtol=1e-12, atol=1e-12)
        assert (actual_down[observed] >= actual_total[observed] - 1e-12).all()
        scalar_checked += int(observed.sum())
        missing += int((~observed).sum())
    return dict(valid_cells=scalar_checked, unknown_cells=missing)


def forward_downside(returns, dates, endpoints):
    risk = pd.DataFrame(np.nan, index=dates, columns=returns.columns)
    for day, end in zip(dates, endpoints, strict=True):
        sample = returns.loc[(returns.index > day) & (returns.index <= end)]
        assert len(sample)
        risk.loc[day] = -np.sqrt(sample.clip(upper=0).pow(2).mean(skipna=False))
    return risk


def main():
    parser = ArgumentParser()
    parser.add_argument("cohort", choices=("US_early", "US_recent", "HK"))
    parser.add_argument("--revision", default="v1")
    args = parser.parse_args()
    out = HERE / "runtime" / f"inputs_{args.cohort}_{args.revision}"
    out.mkdir(parents=True)
    protocol = read(HERE / "protocol.json")
    assert sha(HERE / "protocol.json") == read(HERE / "freeze_receipt.json")["protocol_sha256"]
    hashes = {}
    paths = {key: bind(hashes, item["path"], item["sha256"]) for key, item in protocol["inputs"].items()}
    for event in read(paths["restored_cash_sources"]):
        bind(hashes, event["source_file"], event["source_sha256"])
    rules = protocol["cohorts"][args.cohort]
    market = rules["market"]
    item = read(paths[args.cohort])["markets"][market]
    early = read(paths["restored_early"])["markets"]["US"]
    early_config = read(bind(hashes, early["base_config"], early["base_config_sha256"]))
    if args.cohort == "US_early":
        item.update(base_config=early["base_config"], base_config_sha256=early["base_config_sha256"])
    cfg = read(bind(hashes, item["base_config"], item["base_config_sha256"]))
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    close, returns, actions, raw = market_inputs(market, paths, cfg, early_config["us_corporate_actions"], hashes)
    base = base_scores(item, close.columns, dates, f"score_monthly_{rules['score_policy']}", hashes)
    registry = Registry()
    assert registry.health()["failed"] == 0
    ids = [protocol["factor"]["id"], protocol["factor"]["control_id"]]
    panel = {"close": close, "session_return": returns}
    downside, total = [registry.compute(id_, panel).reindex(dates) for id_ in ids]
    audited = audit_factors(returns, downside, total, dates, protocol["factor"]["window"])
    pivot = dates[len(dates)//2]
    changed = returns.where(returns.index.to_series() <= pivot, other=returns * -2, axis=0)
    for id_, observed in zip(ids, (downside, total), strict=True):
        recomputed = registry.compute(id_, dict(panel, session_return=changed)).reindex(dates)
        pd.testing.assert_frame_equal(observed.loc[:pivot], recomputed.loc[:pivot], check_exact=True)
    common = base.notna() & total.notna()
    assert total.notna().equals(downside.notna()) and common.sum(axis=1).min() >= max(5, rules["top_k"])
    base_rank = base.where(common).rank(axis=1, pct=True)
    scores = dict(baseline=base_rank, raw_downside=downside.where(common), raw_total_rms=total.where(common))
    for policy, raw_score in (("total_rms_blend", total), ("downside_blend", downside)):
        risk_rank = raw_score.where(common).rank(axis=1, pct=True)
        scores[policy] = combine_factors({"base": base_rank, "risk": risk_rank}, method="explicit",
                                        weights={"base": .75, "risk": .25}, standardize=False).composite.where(common)
        pd.testing.assert_frame_equal(scores[policy], base_rank * .75 + risk_rank * .25, check_exact=True)
    labels, censored = shared.future_labels(market, close, returns, actions, raw, cfg, dates)
    ends = labels["next_month_end"][1]
    labels["next_month_downside"] = (forward_downside(returns, dates, ends), ends)
    labels = {key: (value.where(common), end) for key, (value, end) in labels.items()}
    correlation = [scores["raw_total_rms"].loc[day].corr(scores["raw_downside"].loc[day], method="spearman")
                   for day in dates]
    receipts = shared.run_factor_analysis(out, scores, labels, dates, pd.Timestamp(rules["replay_split"]))
    assert len(receipts) == 45
    files = {}
    for policy in rules["policies"]:
        path = out / f"{policy}.csv"
        scores[policy].to_csv(path, index_label="date")
        bind(hashes, path)
        files[policy] = dict(path=str(path), sha256=hashes[str(path)])
    item["scores"] = files
    item.pop("budget_path", None)
    item.pop("budget_sha256", None)
    save(out / "factor_receipts.json", receipts)
    save(out / "censored_labels.json", censored)
    save(out / "input_review.json", dict(cohort=args.cohort, decisions=len(dates), base_cells=int(base.notna().sum().sum()),
         common_cells=int(common.sum().sum()), min=int(common.sum(axis=1).min()), max=int(common.sum(axis=1).max()),
         nonordinary_events_masked=sum(map(len, actions.values())), formula_audit=audited,
         mean_same_session_raw_rank_correlation=float(np.nanmean(correlation)),
         label_cells={key:int(value.notna().sum().sum()) for key,(value,_) in labels.items()},
         future_perturbation_invariant=True))
    for owner in [HERE / "protocol.json", HERE / "freeze_receipt.json", Path(__file__), Path(shared.__file__),
                  ROOT / "agent/src/factors/registry.py", ROOT / "agent/src/tools/factor_analysis_tool.py",
                  ROOT / "agent/src/quantlib/combination.py", ROOT / "agent/backtest/loaders/monthly_volatility_inputs.py",
                  *[ROOT / f"agent/src/factors/zoo/core/{name.removeprefix('core_')}.py" for name in ids]]:
        bind(hashes, owner)
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(out / "prepared.json", dict(cohort=args.cohort, protocol_sha256=sha(HERE / "protocol.json"),
                                     markets={market:item}, source_and_input_hashes=hashes))
    print("PREPARED", args.cohort, len(receipts), audited, flush=True)


if __name__ == "__main__":
    main()
