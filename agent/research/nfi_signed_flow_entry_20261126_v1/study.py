"""Screen seven-day signed quote flow on complete archived NFI campaigns."""

from math import fsum, log
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import OneHotEncoder, StandardScaler


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from nfi_entry_payoff_20261126_v1.study import AUDITOR, as_panel, stats_from
from nfi_liquidity_conditioned_entry_20261126_v1.study import (
    CASES, EXTENDED, evaluate, find_receipt, freeze_account,
)
from perp_discount_reversal_20261126_v1.study import AGENT, DELAY, Registry, checked, read, receipt, write


DAY = pd.Timedelta(days=1)
WINDOW = 7
START = pd.Timestamp("2025-01-01", tz="UTC")
YEAR_SPLIT = pd.Timestamp("2026-01-01", tz="UTC")
LATE = pd.Timestamp("2026-11-10", tz="UTC")
COSTS = (15, 8)
FEATURES = ("directional_price", "directional_absolute_flow", "directional_normalized_flow")
TERMS = {"tag": (), "price": (0,), "absolute_flow": (0, 1), "normalized_flow": (0, 2)}
MODELS = {name: f"core_nfi_flow_{name}" for name in TERMS}
CANDIDATE = MODELS["normalized_flow"]
CONTROLS = tuple(value for value in MODELS.values() if value != CANDIDATE)


def holdout_account(cost):
    comparison = receipt(EXTENDED / f"recent_two_year_{cost}bp_12_verified.json")
    row = read(checked(comparison))["account"]
    proof = read(checked(row["proof"]))
    assert proof["five_minute_nav_reconciliation"]["passed"] and proof["periods"]["continuous"]["marks"] == 199872
    sources = proof["sources"]
    nav = find_receipt(sources, ".parquet")
    folder = checked(nav).parent
    result = find_receipt(sources, "/result.json")
    assert read(checked(result))["cost_bps_per_side"] == cost
    return {"comparison": comparison, "reconciliation": row["proof"],
            "native": find_receipt(sources, ".zip"), "nav": nav,
            "plan": row["registered_plan"], "approvals": receipt(folder / "initial_entry_checks.json"),
            "cost": cost}


def daily_source(account):
    plan = read(checked(account["plan"]))
    schedule = read(checked(plan["historical_schedule"]))
    return {pair: value.get("source", value) for pair, value in schedule["daily_sources"].items()}


def derived(raw):
    complete = raw["turnover"].rolling(WINDOW).count().eq(WINDOW)
    turnover = raw["turnover"].rolling(WINDOW).sum()
    signed = (2 * raw["buy"] - raw["turnover"]).rolling(WINDOW).sum()
    return raw.assign(price=np.log(raw["close"]).diff(WINDOW), signed=signed,
                      ratio=signed.div(turnover)).where(complete)


def prepared(sources):
    inputs = {}
    checked_fields = 0
    for pair, source in sources.items():
        archive = read(checked(source))
        assert all(int(row[6]) == int(row[0]) + 86_400_000 - 1 for row in archive)
        available = pd.to_datetime([int(row[0]) for row in archive], unit="ms", utc=True).as_unit("ns") + DAY
        assert available.is_unique and available.is_monotonic_increasing and available.equals(available.normalize())
        raw = pd.DataFrame({
            "close": [float(row[4]) for row in archive],
            "turnover": [float(row[7]) for row in archive],
            "buy": [float(row[10]) for row in archive],
        }, index=available).asfreq("D")
        valid = (raw["turnover"].gt(0) & raw["close"].gt(0)
                 & raw["buy"].ge(0) & raw["buy"].le(raw["turnover"])
                 & np.isfinite(raw).all(axis=1))
        raw = raw.where(valid)
        values = derived(raw)
        prefix = raw.iloc[:len(raw) // 2]
        if len(prefix):
            pd.testing.assert_frame_equal(derived(prefix), values.loc[prefix.index], check_exact=True)
        dates = values.dropna().index
        for clock in dates[sorted({0, len(dates) // 2, len(dates) - 1})] if len(dates) else ():
            segment = raw.loc[clock - WINDOW * DAY:clock]
            direct_flow = fsum(2 * x.buy - x.turnover for x in segment.iloc[1:].itertuples())
            direct_ratio = direct_flow / fsum(segment["turnover"].iloc[1:])
            direct_price = log(segment["close"].iloc[-1] / segment["close"].iloc[0])
            np.testing.assert_allclose(values.at[clock, "signed"], direct_flow, rtol=1e-12, atol=1e-4)
            np.testing.assert_allclose(values.loc[clock, ["ratio", "price"]],
                                       (direct_ratio, direct_price), rtol=0, atol=1e-13)
            checked_fields += 1
        inputs[pair] = values
    return inputs, {"daily_sources": len(inputs), "portfolio_independent_formula_checks": checked_fields}


def campaigns(account, daily):
    plan = read(checked(account["plan"]))
    candidate, = plan["candidates"]
    assert candidate["strategy"] == "FlatTopBoost" and candidate["max_open_trades"] == 12
    assert plan["initial_equity_usdt"] == 1000 and plan["allowed_leverage"] == 3
    strategy = {key: receipt(checked(item))["sha256"] for key, item in candidate["source_files"].items()}
    schedule = read(checked(plan["historical_schedule"]))["days"]
    nav = pd.read_parquet(checked(account["nav"]), columns=["date", "marked_equity"]).set_index("date").marked_equity
    expected = pd.date_range(plan["start"], plan["comparison_end"], freq="5min").as_unit("ns")
    assert nav.index.as_unit("ns").equals(expected) and nav.iloc[0] == 1000
    approvals = {(row["pair"], pd.Timestamp(row["time"])) for row in read(checked(account["approvals"]))
                 if row["accepted"] and row["inside_current_pool"]}
    rows = []
    omitted = dict.fromkeys(("force_exit", "approval_clock", "prior_equity", "missing_daily_inputs"), 0)
    trades = stats_from(checked(account["native"]))["trades"]
    for trade in trades:
        if trade["exit_reason"] == "force_exit":
            omitted["force_exit"] += 1
            continue
        pair = trade["pair"]
        first = next(order for order in trade["orders"] if order["ft_is_entry"])
        ms = first["order_filled_timestamp"]
        fill = pd.Timestamp(ms, unit="ms", tz="UTC")
        if (pair, fill) not in approvals or trade["open_timestamp"] != ms:
            omitted["approval_clock"] += 1
            continue
        clock = fill - DELAY
        prior = nav.get(clock)
        if prior is None or not np.isfinite(prior) or prior <= 0:
            omitted["prior_equity"] += 1
            continue
        day = clock.normalize()
        tape = daily[pair]
        pool = schedule[day.date().isoformat()]
        if day not in tape.index or tape.loc[day].isna().any() or pair not in pool["ranked_quote_volume"]:
            omitted["missing_daily_inputs"] += 1
            continue
        observed = tape.loc[day]
        # Cross-check raw quote turnover against the frozen selection archive.
        assert pd.Timestamp(pool["latest_input_close"]) < day <= clock < fill
        np.testing.assert_allclose(observed["turnover"], pool["ranked_quote_volume"][pair], rtol=1e-14, atol=0)
        sign = -1 if trade["is_short"] else 1
        closed = pd.Timestamp(trade["close_timestamp"], unit="ms", tz="UTC")
        assert fill <= closed <= expected[-1]
        rows.append({
            "clock": fill, "closed": closed, "pair": pair, "close": observed["close"],
            "tag": f"{sign}:" + ",".join(sorted(trade["enter_tag"].split())),
            "directional_price": sign * observed["price"],
            "directional_absolute_flow": sign * np.sign(observed["signed"]) * np.log1p(abs(observed["signed"])),
            "directional_normalized_flow": sign * observed["ratio"],
            "profit_abs": trade["profit_abs"], "payoff": trade["profit_abs"] / prior,
        })
    scores = pd.DataFrame(rows).sort_values(["clock", "pair"], kind="stable").reset_index(drop=True)
    scores["week"] = scores.clock.dt.normalize() - pd.to_timedelta(scores.clock.dt.weekday, unit="D")
    scores["slot"] = scores.groupby("week").cumcount().map(str)
    assert len(scores) + sum(omitted.values()) == len(trades)
    assert not scores.duplicated(["clock", "pair"]).any()
    return scores, {"matches": len(scores), "original_trades": len(trades),
                    "omissions": omitted, "source_sha256": strategy, "window": [plan["start"], plan["comparison_end"]]}


class FrozenModels:
    def __init__(self, train):
        self.tags = OneHotEncoder(sparse_output=False, handle_unknown="ignore").fit(train[["tag"]])
        self.scale = StandardScaler().fit(train[list(FEATURES)])
        target = train.payoff.ge(.01)
        self.models = {name: LogisticRegression(C=1, solver="lbfgs", max_iter=2000)
                       .fit(self.design(train, fields), target) for name, fields in TERMS.items()}

    def design(self, rows, fields):
        tags = self.tags.transform(rows[["tag"]])
        terms = self.scale.transform(rows[list(FEATURES)])[:, list(fields)]
        return np.column_stack((tags, terms))

    def score(self, registry, rows):
        features = {"close": as_panel(rows, "close")}
        linear, expected = {}, {}
        for name, fields in TERMS.items():
            values = self.design(rows, fields)
            linear[f"{name}_logit"] = self.models[name].decision_function(values)
            expected[name] = self.models[name].predict_proba(values)[:, 1]
        enriched = rows.assign(**linear)
        features.update({key: as_panel(enriched, key) for key in linear})
        scores = {identifier: registry.compute(identifier, features) for identifier in MODELS.values()}
        for name, identifier in MODELS.items():
            values = scores[identifier]
            np.testing.assert_array_equal(values.notna(), features["close"].notna())
            enriched[identifier] = [values.at[week, slot] for week, slot in zip(rows.week, rows.slot, strict=True)]
            np.testing.assert_allclose(enriched[identifier], expected[name], rtol=0, atol=1e-14)
        return enriched, scores

    def receipt(self):
        return {"tags": self.tags.categories_[0].tolist(), "features": list(FEATURES),
                "feature_mean": self.scale.mean_.tolist(), "feature_scale": self.scale.scale_.tolist(),
                "models": {name: {"coef": model.coef_[0].tolist(), "intercept": float(model.intercept_[0])}
                           for name, model in self.models.items()}}


def admission(results, coefficient):
    tests = {"positive_training_flow_coefficient": bool(coefficient > 0)}
    for cost in COSTS:
        yearly = [results[f"{year}_{cost}bp"] for year in ("2025", "2026")]
        for year, run in zip(("2025", "2026"), yearly, strict=True):
            current = run["models"][CANDIDATE]
            quarter = current["matched_quarter"]
            controls = [run["models"][key] for key in CONTROLS]
            tests[f"{year}_{cost}bp"] = {
                "support": run["all_events"]["selected"] >= 100 and run["common_weeks"] >= 20,
                "rank_ic": run["common_week_ic"][CANDIDATE] > max(run["common_week_ic"][key] for key in CONTROLS),
                "precision": current["average_precision"] > max(model["average_precision"] for model in controls),
                "equal_count_net": quarter["mean_payoff"] > max(model["matched_quarter"]["mean_payoff"] for model in controls),
                "equal_count_winners": quarter["wins_at_least_1pct"] >= max(model["matched_quarter"]["wins_at_least_1pct"]
                                                                          for model in controls),
                "equal_count_losses": quarter["losses_at_least_1pct"] <= min(model["matched_quarter"]["losses_at_least_1pct"]
                                                                           for model in controls),
                "fixed_cutoff_support": current["fixed_training_cutoff"]["selected"] >= 20,
            }
        def pooled(key, selection):
            stats = [run["models"][key][selection] for run in yearly]
            count = sum(row["selected"] for row in stats)
            payoff = fsum(row["mean_payoff"] * row["selected"] for row in stats if row["selected"])
            return sum(row["wins_at_least_1pct"] for row in stats), payoff / count if count else -np.inf

        for selection in ("matched_quarter", "fixed_training_cutoff"):
            current_winners, current_payoff = pooled(CANDIDATE, selection)
            controls = [pooled(key, selection) for key in CONTROLS]
            tests[f"{cost}bp_{selection}_pooled"] = all(
                current_winners > winners and current_payoff >= payoff for winners, payoff in controls
            )
    return {"checks": tests, "advance": all(all(item.values()) if isinstance(item, dict) else item for item in tests.values())}


def main():
    train = freeze_account(*CASES["train_2024_15bp"])
    holdout = {str(cost): holdout_account(cost) for cost in COSTS}
    later_source = freeze_account(*CASES["later_15bp"])
    sources = {"train": daily_source(train), "holdout": daily_source(later_source)}
    files = [Path(__file__), HERE / "protocol.json", Path(AUDITOR),
             *(HERE.parent / name / "study.py" for name in ("nfi_entry_payoff_20261126_v1",
                "nfi_liquidity_conditioned_entry_20261126_v1", "crypto_signed_semivariance_20261126_v1",
                "perp_discount_reversal_20261126_v1")),
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                        "src/tools/factor_analysis_tool.py", "src/skills/factor-research/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    frozen = {"files": [receipt(file) for file in files], "train": train, "holdout": holdout,
              "quotes_source_account": later_source, "daily_inputs": sources, "outcomes_seen_at_freeze": False,
              "vibe_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip()}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert read(anchor) == frozen
    else:
        write(anchor, frozen)

    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS.values()) and not registry.health()["failed"]
    train_daily, train_check = prepared(sources["train"])
    train_rows, train_coverage = campaigns(train, train_daily)
    assert train_rows.closed.max() < START and train_rows.clock.min().year == 2024
    model = FrozenModels(train_rows)
    train_scored, _ = model.score(registry, train_rows)
    cutoffs = {key: float(train_scored[key].quantile(.75)) for key in MODELS.values()}
    saved = model.receipt()
    write(HERE / "model.json", {**saved, "thresholds": cutoffs, "latest_training_close": str(train_rows.closed.max())})

    daily, source_check = prepared(sources["holdout"])
    folder = HERE / "diagnostics"
    folder.mkdir()
    results, coverage = {}, {}
    for cost, account in holdout.items():
        rows, audit = campaigns(account, daily)
        assert rows.clock.min() >= START and audit["source_sha256"] == train_coverage["source_sha256"]
        coverage[cost] = audit
        for year, start, end in (("2025", START, YEAR_SPLIT), ("2026", YEAR_SPLIT, LATE),
                                 ("late", LATE, pd.Timestamp(audit["window"][-1]) + DELAY)):
            label = f"{year}_{cost}bp"
            chosen = rows[(rows.clock >= start) & (rows.clock < end)]
            enriched, scores = model.score(registry, chosen)
            results[label] = evaluate(enriched, scores, cutoffs, {"window": [start, end]},
                                      folder / label, later=year == "late")
            print(label, len(chosen), results[label].get("common_weeks", 0), flush=True)
    verdict = admission(results, model.models["normalized_flow"].coef_[0][-1])
    write(HERE / "result.json", {"freeze": receipt(anchor), "model": receipt(HERE / "model.json"),
                                 "training_coverage": train_coverage, "holdout_coverage": coverage,
                                 "source_checks": {"train": train_check, "holdout": source_check},
                                 "held_out": results, **verdict, "native_factor_analysis_runs": 16,
                                 "new_native_accounts": 0, "orders_enabled": False})
    print("advance", verdict["advance"], flush=True)


if __name__ == "__main__":
    main()
