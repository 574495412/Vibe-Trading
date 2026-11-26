"""Compare a market-dispersion momentum switch with frozen directional controls."""

from pathlib import Path
from statistics import median
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_extreme_bar_skew_20261126_v1.study import funded_cash
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, GATE, IndependentShardRead, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write


START = pd.Timestamp("2025-01-01T00:05:00Z")
YEARS = ("2025", "2026")
LOOKBACK = 90
HORIZON = 7
BTC = "BTC/USDT:USDT"
CANDIDATE = "core_crypto_dispersion_switch"
CONTROLS = ("core_crypto_dispersion_btc_control", "core_crypto_dispersion_momentum", "core_crypto_dispersion_reversal")
MODELS = (CANDIDATE, *CONTROLS)


def past_prices(reader, pair, clocks):
    frame = reader(pair, "1d-futures")
    close = positive_series(frame, "close", positive_volume=True)
    assert close.index.equals(close.index.normalize())
    known = close.shift(freq=DAY + DELAY)
    index = pd.date_range(clocks[0] - HORIZON * DAY, clocks[-1], freq="D").as_unit("ns")
    fixed = known.reindex(index)
    log_price = np.log(fixed)
    complete = fixed.rolling(HORIZON + 1).count().eq(HORIZON + 1)
    seven = log_price.diff(HORIZON).where(complete)
    return fixed.reindex(clocks), seven.reindex(clocks), log_price.diff().pow(2).rolling(HORIZON).sum().pow(.5).reindex(clocks)


def regime(values):
    threshold = values.shift().rolling(LOOKBACK).median()
    return values.ge(threshold).where(values.notna() & threshold.notna(), np.nan).astype(float)


def verify_regime(values, flags):
    count = 0
    for i in range(LOOKBACK, len(values)):
        current = values.iloc[i]
        sample = values.iloc[i - LOOKBACK:i]
        if sample.notna().all() and pd.notna(current):
            assert flags.iloc[i] == (current >= median(sample))
            count += 1
        else:
            assert pd.isna(flags.iloc[i])
    return count


def prepare(manifest):
    source = read(checked(manifest))
    stop = pd.Timestamp(source["stop_exclusive"])
    clocks = pd.date_range(START - LOOKBACK * DAY, stop - DAY - DELAY, freq="D").as_unit("ns")
    schedule = read(checked(source["schedule"]))["days"]
    daily = [schedule[clock.date().isoformat()] for clock in clocks]
    assert all(len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < clock
               for row, clock in zip(daily, clocks, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in daily], index=clocks).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest)
    closes, moves = {}, {}
    btc_close, btc_return, btc_vol = past_prices(reader, BTC, clocks)
    for pair in active:
        if pair == BTC:
            closes[pair], moves[pair] = btc_close, btc_return
        else:
            closes[pair], moves[pair], _ = past_prices(reader, pair, clocks)
    returns = pd.DataFrame(moves).where(active)
    quartiles = returns.quantile([.25, .75], axis=1, interpolation="linear")
    dispersion = (quartiles.loc[.75] - quartiles.loc[.25]).where(returns.count(axis=1) >= 40)
    market_flag, btc_flag = regime(dispersion), regime(btc_vol)
    checks = {"market_flags": verify_regime(dispersion, market_flag), "btc_flags": verify_regime(btc_vol, btc_flag)}
    for t in dispersion.dropna().index:
        a, b = np.percentile(sorted(returns.loc[t].dropna()), [25, 75])
        assert np.isclose(b - a, dispersion.at[t], rtol=0, atol=1e-15)
    clocks = clocks[(clocks >= START) & (clocks.year == (clocks + DAY + DELAY).year)]
    clocks = clocks[market_flag.reindex(clocks).notna() & btc_flag.reindex(clocks).notna()]
    returns = returns.loc[clocks]
    mask = returns.notna()
    price = pd.DataFrame(closes).loc[clocks].where(mask)
    labels = {name: {} for name in ("gross", "funding")}
    settlements = 0
    for pair in returns:
        pair_clocks = clocks[mask[pair]]
        if not len(pair_clocks):
            continue
        tape = reader(pair, "5m-futures")
        opens = positive_series(tape, "open", positive_volume=True)
        entry = opens.reindex(pair_clocks + DELAY).set_axis(pair_clocks)
        exit_ = opens.reindex(pair_clocks + DAY + DELAY).set_axis(pair_clocks)
        labels["gross"][pair] = exit_.div(entry).sub(1)
        marks = positive_series(reader(pair, "1h-mark"), "open")
        cash, verified = funded_cash(reader(pair, "1h-funding_rate"), marks, pair_clocks)
        labels["funding"][pair] = cash.div(entry)
        settlements += verified
    panel = {"close": price, "seven_day_return": returns}
    for name, flags in (("high_dispersion", market_flag), ("high_btc_volatility", btc_flag)):
        values = pd.concat([flags.loc[clocks]] * len(returns.columns), axis=1)
        values.columns = returns.columns
        panel[name] = values.where(mask)
    target = {name: pd.DataFrame(rows, index=clocks).reindex(columns=returns.columns) for name, rows in labels.items()}
    evidence = {**checks, "funding_sums_verified": settlements, "source_reads": dict(reader.calls), "candidate_clocks": len(clocks),
                "high_dispersion_clocks": int(market_flag.loc[clocks].sum()), "high_btc_volatility_clocks": int(btc_flag.loc[clocks].sum()),
                "switch_disagreement_clocks": int((market_flag.loc[clocks] != btc_flag.loc[clocks]).sum())}
    return panel, target, evidence


def admission(sections):
    pooled = sections["pooled"]["native"]["with_funding"]
    flags = {"pooled_rank_ic": pooled[CANDIDATE]["ic_mean"] > max(.03, *(pooled[name]["ic_mean"] for name in CONTROLS)),
             "annual_rank_ic_and_support": all(sections[y]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0
                                              and len(sections[y]["matched_economic_dates"]) >= 250 for y in YEARS)}
    sides = {}
    for side in ("long", "short"):
        checks = dict(flags)
        for bps in map(str, COSTS):
            basis = sections["pooled"]["by_cost_bp"][bps]
            row = basis[CANDIDATE][side]
            checks[f"tails_{bps}bp"] = all(row["up_5pct"] > basis[name][side]["up_5pct"]
                                          and row["down_5pct"] <= basis[name][side]["down_5pct"] for name in CONTROLS)
            for year in YEARS:
                annual = sections[year]["by_cost_bp"][bps]
                checks[f"mean_{year}_{bps}bp"] = annual[CANDIDATE][side]["mean"] > max(
                    0, *(annual[name][side]["mean"] for name in CONTROLS),
                )
        sides[side] = {"advance": all(checks.values()), "checks": checks}
    return sides


def main():
    gate = receipt(GATE)
    validated = read(checked(gate))
    assert validated["checked_full_native_runner_and_sources"]
    files = [HERE / "protocol.json", Path(__file__), AGENT.parent / "pyproject.toml",
             *(HERE.parent / name / "study.py" for name in ("crypto_extreme_bar_skew_20261126_v1",
                 "crypto_weekly_high_anchor_20261126_v1", "crypto_signed_semivariance_20261126_v1",
                 "perp_discount_reversal_20261126_v1")),
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/tools/factor_analysis_tool.py", "src/skills/factor-research/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    path = HERE / "freeze.json"
    frozen = {"files": [receipt(file) for file in files], "market_gate": gate, "manifest": validated["manifest"],
              "source_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
              "economics_observed_at_freeze": False}
    if path.exists():
        assert read(path) == frozen
    else:
        write(path, frozen)
    panel, label, coverage = prepare(validated["manifest"])
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {name: registry.compute(name, panel) for name in MODELS}
    assert all(score.notna().equals(panel["close"].notna()) for score in scores.values())
    output = HERE / "diagnostics"
    output.mkdir()
    clocks = panel["close"].index
    sections = {}
    for year in (*YEARS, "pooled"):
        use = clocks if year == "pooled" else clocks[clocks.year == int(year)]
        sections[year] = evaluate(output / year, {name: score.loc[use] for name, score in scores.items()},
                                  {name: values.loc[use] for name, values in label.items()})
        print(year, len(sections[year]["matched_economic_dates"]), flush=True)
    verdict = admission(sections)
    write(HERE / "result.json", {"freeze": receipt(path), "coverage": coverage, "sections": sections,
                                 "diagnostics": 24, "admission": verdict, "funded_accounts": 0,
                                 "orders_enabled": False})
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
