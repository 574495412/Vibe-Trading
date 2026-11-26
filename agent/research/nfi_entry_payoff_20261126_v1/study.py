"""Chronological entry-payoff diagnostics on actual NFI X8 fills."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.preprocessing import OneHotEncoder, StandardScaler


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, HOUR, Registry, checked, loaded_bars, native_review, read, receipt, write,
)

sys.path.insert(0, str(FT))
from research.crypto.nfi40_account_admission_20261117_v1.account_audit import stats_from


CONTROL = "core_nfi_tag_payoff"
CANDIDATE = "core_nfi_entry_payoff"
FACTORS = (CONTROL, CANDIDATE)
MARKET = ("relative_4h", "relative_24h", "asset_vol_24h", "btc_vol_24h")
ORIGINAL = (FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
            / "bounded_native_blocks/annual_original_15bp")
REGISTRY = FT / "research/crypto/nfi80_historical_universe_20261109/v003"
AUDITOR = FT / "research/crypto/nfi40_account_admission_20261117_v1/account_audit.py"
HOLDOUT = pd.Timestamp("2026-01-01", tz="UTC")
BREAK = pd.Timestamp("2026-07-01", tz="UTC")


def inputs():
    account_2025 = ORIGINAL / "account_reconciled.json"
    before = read(account_2025)
    assert before["five_minute_nav_reconciliation"]["passed"]
    annual_artifacts = {checked(row).suffix: row for row in before["sources"]}
    verification = read(REGISTRY / "verification.json")
    assert verification["all_four_independent_cash_audits_passed"] and verification["all_four_native_exits_zero"]
    comparison = read(checked(verification["final_comparison"]))
    artifacts = {"train": {
        "native": annual_artifacts[".zip"], "nav": annual_artifacts[".parquet"],
        "plan": receipt(ORIGINAL / "account/registered_plan.json"),
        "approvals": receipt(ORIGINAL / "account/initial_entry_checks.json"),
    }}
    for bps in ("15", "8"):
        row, = [case for case in comparison["accounts"] if case["case"] == "original"
                and case["universe"] == "daily" and case["cost_bps_per_side"] == int(bps)]
        assert row["leverage"] == 3 and row["max_open_trades"] == 12
        output = checked(row["observed_equity"]).parent
        artifacts[bps] = {"native": row["native_archive"], "nav": row["observed_equity"],
                          "plan": receipt(output / "registered_plan.json"),
                          "approvals": receipt(output / "initial_entry_checks.json")}
    return artifacts


def returns_at(close, clock):
    prices = close.reindex(pd.date_range(clock - 24 * HOUR, clock, freq="h")).to_numpy()
    if not np.isfinite(prices).all():
        return None
    log_prices = np.log(prices)
    return (log_prices[-1] - log_prices[-5], log_prices[-1] - log_prices[0],
            float(np.sqrt(np.square(np.diff(log_prices)).mean()))), prices[-1]


def data(assets):
    plan = read(checked(assets["plan"]))
    fingerprints = read(checked(plan["data_receipts"]))
    approvals = {(x["pair"], pd.Timestamp(x["time"])) for x in read(checked(assets["approvals"]))
                 if x["accepted"] and x["inside_current_pool"]}
    curve = pd.read_parquet(checked(assets["nav"])).set_index("date").marked_equity
    grid = pd.date_range(plan["start"], plan["comparison_end"], freq="5min")
    assert curve.index.as_unit("ns").equals(grid.as_unit("ns"))
    assert curve.iloc[0] == plan["initial_equity_usdt"] == 1000
    trades = stats_from(checked(assets["native"]))["trades"]
    eligible = {row["pair"] for row in trades if row["exit_reason"] != "force_exit"} | {BTC}
    quotes = {}
    for pair in sorted(eligible):
        z = loaded_bars(plan, fingerprints, pair, "1h", "close")
        assert z.index.equals(z.index.floor("h"))
        quotes[pair] = z.set_axis(z.index + HOUR)
    omissions = {"force_exit": 0, "no_same_clock_approval": 0, "unknown_prior_equity": 0,
                 "incomplete_24h": 0}
    rows = []
    for trade in trades:
        if trade["exit_reason"] == "force_exit":
            omissions["force_exit"] += 1
            continue
        pair = trade["pair"]
        first = next(order for order in trade["orders"] if order["ft_is_entry"])
        fill = pd.Timestamp(first["order_filled_timestamp"], unit="ms", tz="UTC")
        if (pair, fill) not in approvals or trade["open_timestamp"] != first["order_filled_timestamp"]:
            omissions["no_same_clock_approval"] += 1
            continue
        prior = curve.get(fill - DELAY)
        if prior is None or prior <= 0:
            omissions["unknown_prior_equity"] += 1
            continue
        clock = (fill - DELAY).floor("h")
        asset, btc = returns_at(quotes[pair], clock), returns_at(quotes[BTC], clock)
        if asset is None or btc is None:
            omissions["incomplete_24h"] += 1
            continue
        close = pd.Timestamp(trade["close_date"])
        assert clock <= fill - DELAY < fill <= close <= grid[-1]
        leg, last_price = asset
        reference, _ = btc
        side = -1 if trade["is_short"] else 1
        rows.append({
            "clock": fill, "feature_close": clock, "closed": close, "pair": pair, "close": last_price,
            "tag": f"{side}:" + ",".join(sorted(trade["enter_tag"].split())),
            "relative_4h": side * (leg[0] - reference[0]),
            "relative_24h": side * (leg[1] - reference[1]),
            "asset_vol_24h": leg[2], "btc_vol_24h": reference[2], "pnl_usdt": trade["profit_abs"],
            "prior_equity_usdt": float(prior), "payoff": trade["profit_abs"] / float(prior),
        })
    frame = pd.DataFrame(rows).sort_values(["clock", "pair"], kind="stable").reset_index(drop=True)
    frame["week"] = frame.clock.dt.normalize() - pd.to_timedelta(frame.clock.dt.weekday, unit="D")
    frame["slot"] = frame.groupby("week").cumcount().astype(str)
    assert not frame.duplicated(["clock", "pair"]).any()
    assert len(frame) + sum(omissions.values()) == len(trades)
    source = plan["candidates"][0]["source_files"]["NostalgiaForInfinityX8.py"]
    checked(source)
    return frame, {"omissions": omissions, "usable_events": len(frame), "native_trade_records": len(trades),
                   "plan": assets["plan"], "strategy": source, "data_receipts": plan["data_receipts"]}


class Models:
    def __init__(self, frame):
        self.tags = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(frame[["tag"]])
        self.market = StandardScaler().fit(frame[list(MARKET)])
        tag = self.tags.transform(frame[["tag"]])
        price = self.market.transform(frame[list(MARKET)])
        target = frame.payoff.ge(.01)
        self.control = LogisticRegression(C=1, solver="lbfgs", max_iter=2000).fit(tag, target)
        self.candidate = LogisticRegression(C=1, solver="lbfgs", max_iter=2000).fit(
            np.column_stack([tag, price]), target,
        )

    def components(self, frame):
        tag = self.tags.transform(frame[["tag"]])
        price = self.market.transform(frame[list(MARKET)])
        coef = self.candidate.coef_[0]
        return {
            "control_tag_logit": self.control.intercept_[0] + tag @ self.control.coef_[0],
            "candidate_tag_logit": self.candidate.intercept_[0] + tag @ coef[:tag.shape[1]],
            "market_logit": price @ coef[tag.shape[1]:],
        }

    def evidence(self):
        return {"version": sklearn.__version__, "tag_levels": self.tags.categories_[0].tolist(),
                "market_inputs": list(MARKET), "market_mean": self.market.mean_.tolist(),
                "market_scale": self.market.scale_.tolist(),
                "control": {"coef": self.control.coef_[0].tolist(), "intercept": float(self.control.intercept_[0])},
                "candidate": {"coef": self.candidate.coef_[0].tolist(),
                              "intercept": float(self.candidate.intercept_[0])}}


def as_panel(frame, field):
    return frame.pivot(index="week", columns="slot", values=field)


def score(registry, model, frame):
    enriched = frame.assign(**model.components(frame))
    inputs = {key: as_panel(enriched, key) for key in ("close", "control_tag_logit",
                                                       "candidate_tag_logit", "market_logit")}
    factor_panels = {name: registry.compute(name, inputs) for name in FACTORS}
    for name, panel in factor_panels.items():
        assert panel.notna().equals(inputs["close"].notna())
        enriched[name] = [panel.at[week, slot] for week, slot in zip(frame.week, frame.slot)]
    return enriched, factor_panels


def probability_report(frame, name, threshold):
    selected = frame.loc[frame[name] >= threshold]
    target = frame.payoff.ge(.01)
    return {
        "events": len(frame), "positive_target_events": int(target.sum()),
        "average_precision": float(average_precision_score(target, frame[name])),
        "brier": float(brier_score_loss(target, frame[name])),
        "accepted_at_frozen_threshold": len(selected),
        "accepted_positive": int(selected.payoff.ge(.01).sum()),
        "accepted_negative": int(selected.payoff.le(-.01).sum()),
        "accepted_up_1pct": float(selected.payoff.ge(.01).mean()) if len(selected) else None,
        "accepted_down_1pct": float(selected.payoff.le(-.01).mean()) if len(selected) else None,
        "accepted_mean_payoff": float(selected.payoff.mean()) if len(selected) else None,
    }


def decision(records):
    gates = {}
    for fee, result in records.items():
        control, candidate = (result["probabilities"]["full"][name] for name in FACTORS)
        ic_c, ic_a = (result["weekly_native"][name] for name in FACTORS)
        enough = all(row["accepted_at_frozen_threshold"] >= 20 for row in (control, candidate))
        gates[fee] = {
            "average_precision_improves": candidate["average_precision"] > control["average_precision"],
            "brier_improves": candidate["brier"] < control["brier"],
            "weekly_ic_passes": all(row["status"] == "ok" for row in (ic_c, ic_a))
            and ic_a["ic_count"] >= 20 and ic_a["ic_mean"] > max(.03, ic_c["ic_mean"]),
            "threshold_tails_improve": enough and candidate["accepted_up_1pct"] > control["accepted_up_1pct"]
            and candidate["accepted_down_1pct"] <= control["accepted_down_1pct"],
        }
        if fee == "15":
            gates[fee]["positive_lift_both_halves"] = all(
                result["probabilities"][cut][CANDIDATE]["average_precision"] >
                result["probabilities"][cut][CONTROL]["average_precision"] for cut in ("h1", "h2")
            )
    return gates


def main():
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    zoo = HERE / "zoo"
    source_files = [HERE / "protocol.json", Path(__file__), AUDITOR, REGISTRY / "verification.json",
                    ORIGINAL / "account_reconciled.json",
                    HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
                    HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
                    AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
                    AGENT / "src/tools/factor_analysis_tool.py", *sorted((zoo / "core").glob("*.py"))]
    assets = inputs()
    write(HERE / "freeze.json", {"source_files": [receipt(p) for p in source_files],
                                 "accounts": assets, "new_diagnostic_results_observed": False})
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"], registry.health()
    training, training_scope = data(assets["train"])
    assert training.closed.max() < HOLDOUT and training.feature_close.min().year >= 2024
    model = Models(training)
    fit_values, _ = score(registry, model, training)
    thresholds = {name: float(fit_values[name].quantile(.75)) for name in FACTORS}
    write(HERE / "model.json", {**model.evidence(), "thresholds": thresholds, "last_training_close":
                               training.closed.max().isoformat(), "training_scope": training_scope})
    fit_values.to_csv(output / "training.csv.gz", index=False, compression="gzip")
    records = {}
    for bps in ("15", "8"):
        held_out, scope = data(assets[bps])
        assert held_out.clock.min() >= HOLDOUT and held_out.feature_close.min() >= HOLDOUT
        assert scope["strategy"]["sha256"] == training_scope["strategy"]["sha256"]
        scored, panels = score(registry, model, held_out)
        scored.to_csv(output / f"{bps}bp_held_out.csv.gz", index=False, compression="gzip")
        # Weekly event groups use only full calendar weeks present in the account contract.
        bounds = read(checked(assets[bps]["plan"]))
        start, end = pd.Timestamp(bounds["start"]), pd.Timestamp(bounds["comparison_end"])
        weekly = as_panel(scored, "payoff")
        weekly = weekly.loc[(weekly.index >= start) & (weekly.index + pd.Timedelta(days=7) <= end)]
        labels_csv = output / f"{bps}bp_labels.csv.gz"
        weekly.to_csv(labels_csv, compression="gzip")
        native = {name: native_review(output / f"{bps}bp" / name, panel.loc[weekly.index], labels_csv)
                  for name, panel in panels.items()}
        cohorts = {"full": scored, "h1": scored.loc[scored.clock < BREAK], "h2": scored.loc[scored.clock >= BREAK]}
        probability = {cut: {name: probability_report(rows, name, thresholds[name]) for name in FACTORS}
                       for cut, rows in cohorts.items()}
        records[bps] = {"cohort": scope, "weekly_native": native, "probabilities": probability}
        print(bps, "held-out events", len(scored), flush=True)
    gates = decision(records)
    write(HERE / "result.json", {"fitted_native_entry_events": len(training), "held_out": records,
                                 "gates": gates, "advance": all(all(v.values()) for v in gates.values()),
                                 "native_factor_analysis_runs": 4, "funded_accounts": 0,
                                 "orders_enabled": False})


if __name__ == "__main__":
    main()
