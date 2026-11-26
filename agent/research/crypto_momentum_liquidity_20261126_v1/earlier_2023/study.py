"""Extend the fixed dual sort to earlier, checksummed USD-M history."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from crypto_momentum_liquidity_20261126_v1.study import (
    CONTROLS, COSTS, DAY, DELAY, FT, HOLD, WEEK, checked, evaluate, exposures,
    funding_cash, positive_series, quote_history, read, receipt, signals, write,
)
from research.crypto.nfi80_extended_windows_20261126_v1 import annual_archives as archive
from research.crypto.nfi80_extended_windows_20261126_v1.annual_inputs import candles, load_csv


START = pd.Timestamp("2023-06-05", tz="UTC")
STOP = pd.Timestamp("2024-01-01", tz="UTC")
RAW_BEGIN = pd.Timestamp("2022-12-01", tz="UTC")
DAILY_SEAM = pd.Timestamp("2023-03-01", tz="UTC")
GRID = pd.date_range(START, STOP - HOLD - DELAY, freq="14D").as_unit("ns")
DATA = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
SOURCE = DATA / "annual_2025/factor_2024/input.json"
CACHE = DATA / "dual_sort_2023"
MARKET_KINDS = (("klines", "5m"), ("markPriceKlines", "5m"), ("fundingRate", None))


def months(a, b):
    return [t.strftime("%Y-%m") for t in pd.date_range(a.normalize().replace(day=1), b, freq="MS")]


def market_symbol(pair):
    base, quote = pair.removesuffix(":USDT").split("/")
    assert quote == "USDT"
    return base + quote


def fetch(requests, inventory, label):
    def admit(spec):
        pair, family, month, interval = spec
        return archive.admit_archive(market_symbol(pair), family, month, interval, inventory)

    ordered = sorted(requests)
    with ThreadPoolExecutor(max_workers=10) as pool:
        accepted = dict(zip(ordered, pool.map(admit, ordered), strict=True))
    counts = dict(Counter(row["state"] for row in accepted.values()))
    write(HERE / f"{label}_archives.json", {"counts": counts, "records": [
        {"pair": key[0], **row} for key, row in accepted.items()], "orders_enabled": False})
    print(label, len(accepted), counts, flush=True)
    return accepted


def warm_daily(rows):
    series = []
    for row in rows:
        if "archive" not in row:
            continue
        data = load_csv(row)
        if str(data.iat[0, 0]).startswith("open_time"):
            data = data.iloc[1:]
        stamps = pd.to_datetime(data.iloc[:, 0].astype("int64"), unit="ms", utc=True).dt.as_unit("ns")
        ends = data.iloc[:, 6].astype("int64")
        assert ends.eq(data.iloc[:, 0].astype("int64") + 86_400_000 - 1).all()
        valid = stamps.lt(DAILY_SEAM)
        table = data.loc[valid, [4, 7]].astype("float64")
        table.columns = ["close", "quote"]
        table.index = pd.DatetimeIndex(stamps[valid]) + DAY
        series.append(table.where(table.gt(0) & np.isfinite(table)))
    return pd.concat(series) if series else pd.DataFrame(columns=["close", "quote"], dtype=float)


def panels(source, active, inventory):
    data = source["daily_sources"]
    earlier = fetch({(pair, "klines", m, "1d") for pair in active
                     for m in months(RAW_BEGIN, DAILY_SEAM - DAY)}, inventory, "daily_warmup")
    values = {key: {} for key in ("close", "momentum", "impact")}
    checked_cells = 0
    for pair in active:
        warm = warm_daily([row for key, row in earlier.items() if key[0] == pair])
        local = quote_history(pair, [(data, DAILY_SEAM, STOP)])
        history = pd.concat([warm, local])
        assert isinstance(history.index, pd.DatetimeIndex) and history.index.is_unique and history.index.is_monotonic_increasing
        chosen = GRID[active[pair]]
        for date in chosen:
            expected = source["days"][date.date().isoformat()]["ranked_quote_volume"][pair]
            assert np.isclose(expected, history.at[date, "quote"], rtol=1e-14, atol=0)
        checked_cells += len(chosen)
        features = exposures(history, GRID)
        halfway = GRID[len(GRID) // 2]
        pd.testing.assert_frame_equal(exposures(history.loc[:halfway], GRID[GRID <= halfway]),
                                      features.loc[:halfway], check_exact=True)
        valid = chosen[features.loc[chosen].notna().all(axis=1)]
        for name in values:
            values[name][pair] = features.loc[valid, name]
    joined = {key: pd.DataFrame(rows, index=GRID) for key, rows in values.items()}
    eligible = joined["close"].count(axis=1).ge(40)
    return {name: table.loc[eligible] for name, table in joined.items()}, checked_cells


def as_prices(rows, volume):
    tables = [candles(row) for row in rows]
    if not tables:
        return pd.Series(index=pd.DatetimeIndex([], tz="UTC"), dtype=float)
    frames = pd.concat(tables, ignore_index=True).sort_values("date")
    assert frames.date.is_unique
    return positive_series(frames, "open", positive_volume=volume)


def market_data(panel, inventory):
    by_pair = {pair: panel.index[panel[pair].notna()] for pair in panel}
    wanted = {(pair, family, month, interval) for pair, dates in by_pair.items() for date in dates
              for month in months(date + DELAY, date + HOLD + DELAY) for family, interval in MARKET_KINDS}
    records = fetch(wanted, inventory, "holding")
    raw = {pair: {kind: [] for kind, _ in MARKET_KINDS} for pair in by_pair}
    for key, row in records.items():
        if "archive" in row:
            raw[key[0]][key[1]].append(row)
    gross, fund = {}, {}
    valid_factory = {key: 0 for key, _ in MARKET_KINDS}
    funding_checks = 0
    for pair, index in by_pair.items():
        if not len(index):
            continue
        selected = raw[pair]
        if not all(selected.values()):
            continue
        tape = as_prices(selected["klines"], True)
        marks = as_prices(selected["markPriceKlines"], False)
        settlements = pd.concat([load_csv(row, with_header=True) for row in selected["fundingRate"]])
        stamps = pd.to_datetime(settlements["calc_time"], unit="ms", utc=True).dt.as_unit("ns")
        hour = stamps.dt.floor("h")
        assert (stamps - hour).lt(pd.Timedelta(seconds=1)).all()
        rates = pd.DataFrame({"date": hour, "funding_rate": settlements["last_funding_rate"].astype(float)}).sort_values("date")
        a, one = funding_cash(rates, marks, index)
        b, two = funding_cash(rates, marks, index + WEEK)
        entry = tape.reindex(index + DELAY).set_axis(index)
        exit_ = tape.reindex(index + HOLD + DELAY).set_axis(index)
        gross[pair] = exit_.div(entry).sub(1)
        fund[pair] = (a + b.set_axis(index)).div(entry)
        funding_checks += one + two
        for kind in valid_factory:
            valid_factory[kind] += len(selected[kind])
    tables = {key: pd.DataFrame(rows, index=panel.index).reindex(columns=panel.columns)
              for key, rows in (("gross", gross), ("funding", fund))}
    return tables, {"native_archive_reads": valid_factory, "funding_week_recomputations": funding_checks}


def decide(outcome):
    review = outcome["native"]["with_funding"]
    result = {}
    for candidate, control in CONTROLS.items():
        flags = {"coverage": len(outcome["matched_clocks"]) >= 10,
                 "ic": review[candidate]["ic_mean"] > max(.03, review[control]["ic_mean"])}
        for bp in map(str, COSTS):
            a, b = (outcome["by_cost_bp"][bp][role] for role in (candidate, control))
            flags[f"net_{bp}"] = a["equal_clock_mean"] > max(0, b["equal_clock_mean"])
            flags[f"tails_{bp}"] = a["up_5pct"] > b["up_5pct"] and a["down_5pct"] <= b["down_5pct"]
        result[candidate] = {"checks": flags, "confirmed_earlier_slice": all(flags.values())}
    return result


def main():
    parent = HERE.parent
    prior = read(parent / "result.json")
    freeze_refs = [receipt(p) for p in (HERE / "protocol.json", Path(__file__), Path(archive.__file__),
                                        parent / "result.json", parent / "study.py", SOURCE)]
    old_protocol = read(checked(prior["freeze"]))
    for source_ref in old_protocol["files"]:
        checked(source_ref)
    frozen = {"sources": freeze_refs, "parent_freeze": prior["freeze"],
              "decision_clocks": [date.isoformat() for date in GRID], "early_slice_economics_observed": False}
    freeze_path = HERE / "freeze.json"
    if freeze_path.exists():
        assert read(freeze_path) == frozen
    else:
        write(freeze_path, frozen)
    assert len(GRID) == 14 and GRID[-1] + HOLD + DELAY < STOP
    schedule = read(SOURCE)
    rows = [schedule["days"][date.date().isoformat()] for date in GRID]
    for date, row in zip(GRID, rows, strict=True):
        assert len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < date
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in rows], index=GRID).sort_index(axis=1).eq(True)
    CACHE.mkdir(parents=True, exist_ok=True)
    archive.DEST = CACHE
    inventory = archive.local_archives()
    features, volume_checks = panels(schedule, active, inventory)
    targets, coverage = market_data(features["close"], inventory)
    scores, cells = signals(features)
    outcome = evaluate(HERE / "diagnostics", {**features, **targets}, scores, cells)
    result = {"frozen": receipt(freeze_path), "scheduled_clocks": len(GRID),
              "factor_eligible_clocks": len(features["close"]), "volume_checks": volume_checks,
              "native_factor_analysis_runs": 8, "market_coverage": coverage,
              "outcome": outcome, "decisions": decide(outcome), "parent_admission_changed": False,
              "funded_accounts": 0, "orders_enabled": False}
    write(HERE / "result.json", result)
    print("earlier 2023 matched", len(outcome["matched_clocks"]), result["decisions"], flush=True)


if __name__ == "__main__":
    main()
