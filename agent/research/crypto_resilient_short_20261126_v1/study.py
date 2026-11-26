"""Test a local short signal derived from a public timing observation."""

from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_extreme_bar_skew_20261126_v1.study import funded_cash
from crypto_signed_semivariance_20261126_v1.study import native_checks
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, GATE, IndependentShardRead, positive_series,
)
from perp_discount_reversal_20261126_v1.study import (
    AGENT, FT, Registry, checked, native_review, read, receipt, summarize_tail, write,
)


START = pd.Timestamp("2025-01-01T00:05:00Z")
STOP = pd.Timestamp("2026-08-27T00:00:00Z")
BTC = "BTC/USDT:USDT"
YEARS = ("2025", "2026")
CANDIDATE = "core_crypto_resilient_short"
CONTROLS = ("core_crypto_resilient_short_strength_control", "core_crypto_resilient_short_weakness_control")
MODELS = (CANDIDATE, *CONTROLS)
REFERENCE = "btc_perpetual_short"


def prepare(manifest):
    source = read(checked(manifest))
    schedule = read(checked(source["schedule"]))["days"]
    clocks = pd.date_range(START, STOP - DAY - DELAY, freq="D").as_unit("ns")
    clocks = clocks[clocks.year == (clocks + DAY + DELAY).year]
    selected_pairs = [schedule[clock.date().isoformat()] for clock in clocks]
    assert all(len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < clock
               for row, clock in zip(selected_pairs, clocks, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in selected_pairs], index=clocks).sort_index(axis=1).eq(True)
    assert active[BTC].all()
    reader = IndependentShardRead(manifest)
    state = {name: {} for name in ("close", "prior_close")}
    outcome = {name: {} for name in ("gross", "funding")}
    funding_samples = 0
    for pair in active:
        trade = reader(pair, "5m-futures")
        marks = positive_series(trade, "close", positive_volume=True)
        last = marks.reindex(clocks - DELAY).set_axis(clocks)
        prior = marks.reindex(clocks - DAY - DELAY).set_axis(clocks)
        use = active[pair] & last.notna() & prior.notna()
        state["close"][pair] = last.where(use)
        state["prior_close"][pair] = prior.where(use)
        decisions = clocks[use]
        if not len(decisions):
            continue
        prices = positive_series(trade, "open", positive_volume=True)
        first = prices.reindex(decisions + DELAY).set_axis(decisions)
        final = prices.reindex(decisions + DAY + DELAY).set_axis(decisions)
        future_funding, checks = funded_cash(reader(pair, "1h-funding_rate"),
                                            positive_series(reader(pair, "1h-mark"), "open"), decisions)
        outcome["gross"][pair] = final.div(first).sub(1)
        outcome["funding"][pair] = future_funding.div(first)
        funding_samples += checks
    frame = {name: pd.DataFrame(table, index=clocks) for name, table in state.items()}
    returns = frame["close"].div(frame["prior_close"]).sub(1)
    market = returns.median(axis=1)
    down_days = returns.count(axis=1).ge(40) & market.lt(0)
    candidates = returns.lt(0) & returns.gt(market, axis=0)
    common = down_days & candidates.sum(axis=1).ge(8)
    for t in clocks[common]:
        available = returns.loc[t].dropna().to_numpy()
        independent_down = np.median(available)
        assert independent_down == market.at[t]
        assert int(np.sum((available > independent_down) & (available < 0))) == int(candidates.loc[t].sum())
    frame = {name: table.loc[common] for name, table in frame.items()}
    target = {name: pd.DataFrame(table, index=clocks).reindex(columns=active.columns).loc[common]
              for name, table in outcome.items()}
    evidence = {"raw_dates": len(clocks), "down_dates": int(down_days.sum()), "eligible_before_forward_labels": int(common.sum()),
                "funding_cash_checks": funding_samples, "source_reads": dict(reader.calls)}
    return frame, target, evidence


def economic_groups(scores, target):
    samples = {key: [] for key in (*MODELS, REFERENCE)}
    sessions = []
    for t, row in scores[CANDIDATE].iterrows():
        chosen = {name: ranks.loc[t].dropna().nsmallest(8, keep="first").index.tolist() for name, ranks in scores.items()}
        assert row.loc[chosen[CANDIDATE]].lt(0).all()
        chosen[REFERENCE] = [BTC]
        paired = {name: np.column_stack([target[field].loc[t, pairs] for field in ("gross", "funding")])
                  for name, pairs in chosen.items()}
        if not all(np.isfinite(values).all() for values in paired.values()):
            continue
        for name, rows in paired.items():
            samples[name].extend(rows)
        sessions.append({"clock": t.isoformat(), "symbols": chosen})
    metrics = {}
    for cost in COSTS:
        fee = cost / 10_000
        metrics[str(cost)] = {}
        for name, rows in samples.items():
            if not rows:
                metrics[str(cost)][name] = None
                continue
            price, funding = np.asarray(rows).T
            net = (funding - price - fee * (2 + price)) / (1 + fee)
            metrics[str(cost)][name] = {"mean": float(net.mean()), **summarize_tail(net.tolist())}
    return sessions, metrics


def evaluate(root, scores, target):
    root.mkdir()
    target["funding"].to_csv(root / "funding.csv.gz", compression="gzip")
    outputs, verified = {}, 0
    for name, labels in (("gross", target["gross"]), ("funded", target["gross"] - target["funding"])):
        directory = root / name
        directory.mkdir()
        file = directory / "labels.csv.gz"
        labels.to_csv(file, compression="gzip")
        outputs[name] = {}
        for model, panel in scores.items():
            metrics = native_review(directory / model, panel, file)
            verified += native_checks(directory / model, file, metrics)
            outputs[name][model] = metrics
    matched, economics = economic_groups(scores, target)
    return {"native": outputs, "matched": matched, "economics": economics, "rank_ic_rows_verified": verified}


def admission(sections):
    total = sections["pooled"]["native"]["funded"]
    checks = {
        "pooled_prediction": total[CANDIDATE]["ic_mean"] > max(.03, *(total[n]["ic_mean"] for n in CONTROLS)),
        "annual_prediction": all(sections[y]["native"]["funded"][CANDIDATE]["ic_mean"] > 0 for y in YEARS),
        "annual_support": all(len(sections[y]["matched"]) >= 80 for y in YEARS),
    }
    for cost in map(str, COSTS):
        whole = sections["pooled"]["economics"][cost]
        checks[f"tails_{cost}bp"] = bool(whole[CANDIDATE]) and all(
            whole[CANDIDATE]["up_5pct"] > whole[n]["up_5pct"]
            and whole[CANDIDATE]["down_5pct"] <= whole[n]["down_5pct"] for n in CONTROLS
        )
        for year in YEARS:
            year_result = sections[year]["economics"][cost]
            checks[f"mean_{year}_{cost}bp"] = bool(year_result[CANDIDATE]) and year_result[CANDIDATE]["mean"] > max(
                0, *(year_result[n]["mean"] for n in (*CONTROLS, REFERENCE)),
            )
    return {"advance": all(checks.values()), "checks": checks}


def main():
    gate = receipt(GATE)
    source = read(checked(gate))
    assert source["checked_full_native_runner_and_sources"]
    timing = receipt(HERE.parent / "crypto_public_copy_history_20261126_v1/timing_audit.json")
    sample = read(checked(read(checked(timing))["archived_source"]))
    first_open = min(int(row["openTime"]) for profile in sample["selected"] for row in profile["observations"])
    assert pd.Timestamp(first_open, unit="ms", tz="UTC").normalize() == STOP
    files = [HERE / "protocol.json", Path(__file__), AGENT.parent / "pyproject.toml",
             *(HERE.parent / name / "study.py" for name in ("crypto_extreme_bar_skew_20261126_v1",
                 "crypto_weekly_high_anchor_20261126_v1", "crypto_signed_semivariance_20261126_v1",
                 "perp_discount_reversal_20261126_v1")),
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/tools/factor_analysis_tool.py", "src/skills/factor-research/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    freeze = HERE / "freeze.json"
    registration = {"market_gate": gate, "manifest": source["manifest"], "timing_hypothesis_source": timing,
                    "files": [receipt(file) for file in files], "economics_observed_at_freeze": False,
                    "source_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip()}
    if freeze.exists():
        assert read(freeze) == registration
    else:
        write(freeze, registration)
    panel, target, coverage = prepare(source["manifest"])
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {name: registry.compute(name, panel) for name in MODELS}
    assert all(table.notna().equals(panel["close"].notna()) for table in scores.values())
    output = HERE / "diagnostics"
    output.mkdir()
    sections = {}
    clocks = panel["close"].index
    for year in (*YEARS, "pooled"):
        use = clocks if year == "pooled" else clocks[clocks.year == int(year)]
        sections[year] = evaluate(output / year, {name: table.loc[use] for name, table in scores.items()},
                                  {name: table.loc[use] for name, table in target.items()})
        print(year, len(sections[year]["matched"]), flush=True)
    verdict = admission(sections)
    write(HERE / "result.json", {"freeze": receipt(freeze), "coverage": coverage, "sections": sections,
                                 "admission": verdict, "native_factor_analyses": 18,
                                 "funded_accounts": 0, "orders_enabled": False})
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
