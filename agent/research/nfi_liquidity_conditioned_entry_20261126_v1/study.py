"""Screen a liquidity-conditioned prior return on archived NFI entry outcomes."""

from math import floor, fsum, isclose
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from nfi_entry_payoff_20261126_v1.study import AUDITOR, as_panel, stats_from
from crypto_signed_semivariance_20261126_v1.study import native_checks
from perp_discount_reversal_20261126_v1.study import (
    AGENT, DELAY, FT, Registry, checked, native_review, read, receipt, write,
)


DAY = pd.Timedelta(days=1)
LOOKBACK = 140
EXTENDED = FT / "research/crypto/nfi80_extended_windows_20261126_v1"
ARCHIVE = FT / "research/crypto/nfi80_online_baseline_20261125_v1"
CASES = {
    "train_2024_15bp": (EXTENDED / "annual_2024_fixed12_15bp_verified.json", "annual", 15),
    "2025_15bp": (EXTENDED / "boost14_2025_15bp_frozen_basis.json", "annual", 15),
    "2025_8bp": (EXTENDED / "annual_2025_fixed12_8bp_verified.json", "annual", 8),
    "2026_15bp": (ARCHIVE / "comparison_15bp.json", "archive", 15),
    "2026_8bp": (ARCHIVE / "comparison_8bp.json", "archive", 8),
    "later_15bp": (EXTENDED / "recent_window_15bp_controls.json", "later", 15),
    "later_8bp": (EXTENDED / "recent_window_8bp_controls.json", "later", 8),
}
FEATURES = ("signed_return", "liquidity_rank", "interaction")
MODEL_KEYS = {"tags": 0, "additive": 2, "interaction": 3}
MODEL_IDS = {key: f"core_nfi_liquidity_{key}" for key in MODEL_KEYS}
CANDIDATE = MODEL_IDS["interaction"]
CONTROLS = (MODEL_IDS["tags"], MODEL_IDS["additive"])


def find_receipt(records, suffix):
    selected, = (record for record in records if record["path"].endswith(suffix))
    return selected


def freeze_account(path, kind, cost):
    container = receipt(path)
    details = read(checked(container))
    if kind == "annual":
        records = details["accounts"]["fixed_boost_12"]["receipts"]
        assert read(checked(find_receipt(records, "/completion.json")))["returncode"] == 0
        audit = find_receipt(records, "/account_reconciled.json")
        case = read(checked(audit))
    else:
        audit = container
        case = details["control"] if kind == "archive" else details["accounts"]["fixed_boost_12"]
        records = case["sources"]
    assert case["five_minute_nav_reconciliation"]["passed"]
    nav = find_receipt(records, ".parquet")
    folder = checked(nav).parent
    assert read(checked(find_receipt(records, "/result.json")))["cost_bps_per_side"] == cost
    return {"comparison": container, "reconciliation": audit, "native": find_receipt(records, ".zip"),
            "nav": nav, "plan": receipt(folder / "registered_plan.json"),
            "approvals": receipt(folder / "initial_entry_checks.json"), "cost": cost}


def daily_inputs(plan):
    start, end = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    schedule = read(checked(plan["historical_schedule"]))
    daily = pd.date_range(start, end.normalize(), freq="D")
    wide = pd.date_range(start - (LOOKBACK + 2) * DAY, daily[-1], freq="D")
    windows = [schedule["days"][d.date().isoformat()] for d in daily]
    membership = pd.DataFrame([dict.fromkeys(w["pairs"], True) for w in windows], index=daily)
    membership = membership.sort_index(axis=1).eq(True)
    assert membership.sum(axis=1).eq(80).all()
    source_paths, prices, quote_volume = {}, {}, {}
    for pair in membership:
        entry = schedule["daily_sources"][pair]
        source = entry.get("source", entry)
        archive = read(checked(source))
        source_paths[pair] = source
        opening = np.asarray([int(row[0]) for row in archive], dtype=np.int64)
        ending = np.asarray([int(row[6]) for row in archive], dtype=np.int64)
        assert np.all(ending == opening + 86_400_000 - 1)
        available = pd.DatetimeIndex(pd.to_datetime(opening, unit="ms", utc=True)).as_unit("ns") + DAY
        assert available.equals(available.normalize()) and available.is_unique and available.is_monotonic_increasing
        close = pd.Series([float(row[4]) for row in archive], index=available)
        volume = pd.Series([float(row[7]) for row in archive], index=available)
        prices[pair] = close.where(close.gt(0) & np.isfinite(close)).reindex(wide)
        quote_volume[pair] = volume.where(volume.gt(0) & np.isfinite(volume)).reindex(wide)
    prices = pd.DataFrame(prices, index=wide)
    quote_volume = pd.DataFrame(quote_volume, index=wide)
    for time, window, row in zip(daily, windows, membership.to_numpy(), strict=True):
        assert pd.Timestamp(window["latest_input_close"]) < time
        picked = membership.columns[row]
        np.testing.assert_allclose(quote_volume.loc[time, picked],
                                   [window["ranked_quote_volume"][p] for p in picked], rtol=1e-14, atol=0)
    daily_log_return = np.log(prices).diff()
    relative_impact = prices.pct_change(fill_method=None).abs().div(quote_volume)
    illiquidity = relative_impact.rolling(LOOKBACK).mean()
    active = illiquidity.loc[daily].where(membership)
    support = active.count(axis=1)
    liquidity_rank = (-active).rank(axis=1).sub(1).div(support.sub(1).where(support >= 60), axis=0).mul(2).sub(1)
    assert liquidity_rank.abs().le(1).where(liquidity_rank.notna(), True).all(axis=None)
    midpoint = daily[len(daily) // 2]
    pd.testing.assert_frame_equal(relative_impact.loc[:midpoint].rolling(LOOKBACK).mean(),
                                  illiquidity.loc[:midpoint], check_exact=True)
    return prices, daily_log_return, illiquidity, liquidity_rank, quote_volume, source_paths


def validate_features(prices, volumes, illiquidity, liquidity_rank, events):
    count = 0
    for event in events.drop_duplicates(["feature_close", "pair"]).itertuples():
        sample = pd.date_range(event.feature_close - LOOKBACK * DAY, event.feature_close, freq="D")
        close = prices.loc[sample, event.pair].to_numpy()
        turnover = volumes.loc[sample[1:], event.pair].to_numpy()
        reconstructed = fsum(abs(b / a - 1) / v for a, b, v in zip(close[:-1], close[1:], turnover, strict=True)) / LOOKBACK
        assert isclose(reconstructed, illiquidity.at[event.feature_close, event.pair], rel_tol=1e-9)
        cross = liquidity_rank.loc[event.feature_close]
        assert isclose(cross[event.pair], event.liquidity_rank, abs_tol=1e-15)
        count += 1
    return count


def entry_rows(account, inputs):
    plan = read(checked(account["plan"]))
    case, = plan["candidates"]
    assert case["strategy"] == "FlatTopBoost" and case["max_open_trades"] == 12
    assert plan["initial_equity_usdt"] == 1000 and plan["allowed_leverage"] == 3
    source = {name: receipt(checked(item))["sha256"] for name, item in case["source_files"].items()}
    approvals = {(entry["pair"], pd.Timestamp(entry["time"])) for entry in read(checked(account["approvals"]))
                 if entry["accepted"] and entry["inside_current_pool"]}
    nav = pd.read_parquet(checked(account["nav"])).set_index("date").marked_equity
    clock_grid = pd.date_range(plan["start"], plan["comparison_end"], freq="5min")
    assert nav.index.as_unit("ns").equals(clock_grid.as_unit("ns"))
    prices, returns, impact, ranks, volumes, _ = inputs
    omissions = dict.fromkeys(("force_exit", "approval_clock", "prior_equity", "market_history"), 0)
    trades = stats_from(checked(account["native"]))["trades"]
    added = []
    for trade in trades:
        if trade["exit_reason"] == "force_exit":
            omissions["force_exit"] += 1
            continue
        pair = trade["pair"]
        first = next(order for order in trade["orders"] if order["ft_is_entry"])
        milliseconds = first["order_filled_timestamp"]
        fill = pd.Timestamp(milliseconds, tz="UTC", unit="ms")
        if (pair, fill) not in approvals or trade["open_timestamp"] != milliseconds:
            omissions["approval_clock"] += 1
            continue
        prior = nav.get(fill - DELAY)
        if prior is None or not np.isfinite(prior) or prior <= 0:
            omissions["prior_equity"] += 1
            continue
        day = (fill - DELAY).normalize()
        if day not in ranks.index or not np.isfinite(ranks.at[day, pair]):
            omissions["market_history"] += 1
            continue
        side = -1 if trade["is_short"] else 1
        signed_return = float(side * returns.at[day, pair])
        liquidity = float(ranks.at[day, pair])
        closed = pd.Timestamp(trade["close_timestamp"], unit="ms", tz="UTC")
        assert day <= fill - DELAY < fill <= closed <= clock_grid[-1]
        added.append({"clock": fill, "closed": closed, "feature_close": day, "pair": pair,
                      "tag": f"{side}:" + ",".join(sorted(trade["enter_tag"].split())),
                      "close": prices.at[day, pair], "signed_return": signed_return, "liquidity_rank": liquidity,
                      "interaction": signed_return * liquidity, "profit_abs": trade["profit_abs"],
                      "prior_equity": float(prior), "payoff": trade["profit_abs"] / float(prior)})
    events = pd.DataFrame(added).sort_values(["clock", "pair"], kind="stable").reset_index(drop=True)
    events["week"] = events.clock.dt.normalize() - pd.to_timedelta(events.clock.dt.weekday, unit="D")
    events["slot"] = events.groupby("week").cumcount().map(str)
    assert not events.duplicated(["clock", "pair"]).any()
    assert len(events) + sum(omissions.values()) == len(trades)
    checks = validate_features(prices, volumes, impact, ranks, events)
    return events, {"case": case["name"], "omissions": omissions, "native_trades": len(trades),
                    "events": len(events), "independent_impact_checks": checks, "schedule": plan["historical_schedule"],
                    "strategy": source, "window": [plan["start"], plan["comparison_end"]]}


class Models:
    def __init__(self, train):
        self.encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(train[["tag"]])
        self.scaler = StandardScaler().fit(train[list(FEATURES)])
        target = train.payoff.ge(.01)
        self.models = {key: LogisticRegression(C=1, solver="lbfgs", max_iter=2000).fit(self.design(train, n), target)
                       for key, n in MODEL_KEYS.items()}

    def design(self, rows, count):
        dummies = self.encoder.transform(rows[["tag"]])
        values = self.scaler.transform(rows[list(FEATURES)])
        return np.column_stack((dummies, values[:, :count]))

    def record(self):
        return {"tags": self.encoder.categories_[0].tolist(), "features": list(FEATURES),
                "mean": self.scaler.mean_.tolist(), "scale": self.scaler.scale_.tolist(),
                "models": {key: {"coef": model.coef_[0].tolist(), "intercept": float(model.intercept_[0])}
                           for key, model in self.models.items()}}

    def score(self, registry, rows):
        raw, oracle = {}, {}
        for key, count in MODEL_KEYS.items():
            design = self.design(rows, count)
            raw[f"{key}_logit"] = self.models[key].decision_function(design)
            oracle[key] = self.models[key].predict_proba(design)[:, 1]
        enriched = rows.assign(**raw)
        inputs = {key: as_panel(enriched, key) for key in ("close", *raw)}
        scores = {identifier: registry.compute(identifier, inputs) for identifier in MODEL_IDS.values()}
        for key, identifier in MODEL_IDS.items():
            assert scores[identifier].notna().equals(inputs["close"].notna())
            enriched[identifier] = [scores[identifier].at[week, slot] for week, slot in zip(rows.week, rows.slot, strict=True)]
            np.testing.assert_array_equal(enriched[identifier], oracle[key])
        return enriched, scores


def outcomes(rows):
    return {"selected": len(rows), "wins_at_least_1pct": int(rows.payoff.ge(.01).sum()),
            "losses_at_least_1pct": int(rows.payoff.le(-.01).sum()),
            "mean_payoff": float(rows.payoff.mean()) if len(rows) else None}


def evaluate(events, scores, thresholds, scope, folder, later=False):
    folder.mkdir()
    events.to_csv(folder / "events.csv.gz", index=False, compression="gzip")
    budget = floor(.25 * len(events))
    outcome = events.payoff.ge(.01)
    by_model = {}
    for name in scores:
        ranked = events.sort_values([name, "clock", "pair"], ascending=[False, True, True], kind="stable")
        by_model[name] = {"average_precision": float(average_precision_score(outcome, events[name])) if outcome.any() else None,
                          "matched_quarter": outcomes(ranked.head(budget)),
                          "fixed_training_cutoff": outcomes(events[events[name].ge(thresholds[name])])}
    diagnostics = {"models": by_model, "all_events": outcomes(events)}
    if later:
        return diagnostics
    start, end = map(pd.Timestamp, scope["window"])
    labels = as_panel(events, "payoff")
    labels = labels.loc[(labels.index >= start) & (labels.index + 7 * DAY <= end)]
    quotes = folder / "labels.csv.gz"
    labels.to_csv(quotes, compression="gzip")
    values = {name: native_review(folder / name, panel.loc[labels.index], quotes) for name, panel in scores.items()}
    reconciled = sum(native_checks(folder / model, quotes, result) for model, result in values.items())
    common = pd.concat([pd.read_csv(folder / name / "ic_series.csv", index_col=0)["IC"].rename(name)
                        for name in scores], axis=1).dropna()
    diagnostics.update({"native": values, "common_weeks": len(common), "common_week_ic": common.mean().to_dict(),
                        "rank_ic_reconciliation_rows": reconciled})
    return diagnostics


def gates(result, coeff):
    checks = {"positive_interaction_coefficient": coeff > 0}
    for period in ("2025", "2026"):
        for cost in (15, 8):
            key = f"{period}_{cost}bp"
            item = result[key]
            by_model = item["models"]
            candidate = by_model[CANDIDATE]
            quarter = candidate["matched_quarter"]
            controls = [by_model[n]["matched_quarter"] for n in CONTROLS]
            checks[key] = {
                "rank_ic_and_sample": item["common_weeks"] >= 20 and item["common_week_ic"][CANDIDATE] >
                max(item["common_week_ic"][n] for n in CONTROLS),
                "average_precision": candidate["average_precision"] > max(by_model[n]["average_precision"] for n in CONTROLS),
                "fixed_count_net_payoff": all(quarter["mean_payoff"] > v["mean_payoff"] for v in controls),
                "fixed_count_tail_wins": all(quarter["wins_at_least_1pct"] > v["wins_at_least_1pct"] for v in controls),
                "fixed_count_tail_losses": all(quarter["losses_at_least_1pct"] <= v["losses_at_least_1pct"] for v in controls),
                "frozen_cutoff_sample": candidate["fixed_training_cutoff"]["selected"] >= 20,
            }
    for cost in (15, 8):
        def wins(model):
            return sum(result[f"{year}_{cost}bp"]["models"][model]["fixed_training_cutoff"]["wins_at_least_1pct"]
                       for year in ("2025", "2026"))
        checks[f"pooled_{cost}bp_more_cutoff_winners"] = wins(CANDIDATE) > max(wins(n) for n in CONTROLS)
    return {"checks": checks, "advance": all(all(v.values()) if isinstance(v, dict) else v for v in checks.values())}


def main():
    files = [HERE / name for name in ("study.py", "protocol.json", "source_notes.md", "source_review.json",
                                     "repository_download_challenge.html")]
    files += [Path(AUDITOR), AGENT.parent / "pyproject.toml",
              *(HERE.parent / ancestor / "study.py" for ancestor in (
                  "crypto_panic_rebound_20261126_v1", "perp_discount_reversal_20261126_v1",
                  "nfi_entry_payoff_20261126_v1", "crypto_signed_semivariance_20261126_v1")),
              *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                          "src/tools/factor_analysis_tool.py", "src/tools/doc_reader_tool.py",
                                          "src/skills/factor-research/SKILL.md", "src/skills/strategy-dev-manager/SKILL.md")),
              *sorted((HERE / "zoo/core").glob("*.py"))]
    accounts = {name: freeze_account(*spec) for name, spec in CASES.items()}
    manifests = {"sources": [receipt(file) for file in files], "accounts": accounts,
                 "code_version": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
                 "holdout_results_seen_at_freeze": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert read(anchor) == manifests
    else:
        write(anchor, manifests)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODEL_IDS.values()) and not registry.health()["failed"], registry.health()
    output = HERE / "diagnostics"
    output.mkdir()
    cache, coverage, result = {}, {}, {}
    for name, account in accounts.items():
        plan = read(checked(account["plan"]))
        key = plan["historical_schedule"]["sha256"]
        if key not in cache:
            cache[key] = daily_inputs(plan)
        rows, scope = entry_rows(account, cache[key])
        coverage[name] = scope
        if name.startswith("train"):
            assert rows.closed.max().year == 2024
            model = Models(rows)
            scored, _ = model.score(registry, rows)
            thresholds = {n: float(scored[n].quantile(.75)) for n in MODEL_IDS.values()}
            saved = model.record()
            write(HERE / "model.json", {**saved, "thresholds": thresholds, "latest_close": str(rows.closed.max())})
            scored.to_csv(output / "training.csv.gz", index=False, compression="gzip")
        else:
            assert rows.clock.min().year > 2024
            assert scope["strategy"] == next(iter(coverage.values()))["strategy"]
            scored, scores = model.score(registry, rows)
            result[name] = evaluate(scored, scores, thresholds, scope, output / name, later=name.startswith("later"))
        print(name, scope["events"], scope["omissions"], flush=True)
    decision = gates(result, saved["models"]["interaction"]["coef"][-1])
    write(HERE / "result.json", {"freeze": receipt(anchor), "model": receipt(HERE / "model.json"),
                                 "coverage": coverage, "price_source_receipts_by_schedule": {k: v[-1] for k, v in cache.items()},
                                 "held_out": result, **decision, "native_factor_analysis_runs": 12,
                                 "new_native_accounts": 0, "orders_enabled": False})
    print("advance", decision["advance"], flush=True)


if __name__ == "__main__":
    main()
