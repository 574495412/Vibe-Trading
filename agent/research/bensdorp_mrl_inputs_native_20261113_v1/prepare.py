"""Build native source inputs, not an account or a strategy-return screen."""
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from backtest.loaders.bensdorp_mrl_inputs import bensdorp_mrl_inputs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    protocol = json.loads((HERE / "protocol.json").read_text())
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = HERE.parent / "us_connors_vix_native_20261112_v1/runtime/inputs_full_history"
    price = pd.read_csv(parent / "price.csv", index_col=0, parse_dates=True, float_precision="round_trip")
    blocked = pd.read_csv(parent / "nonordinary.csv", index_col=0, parse_dates=True)
    assert price.shape[1] == 495 and blocked.index.equals(price.index) and blocked.columns.equals(price.columns)
    source = HERE.parent / "broad_price_units_20261105_v1/nominal_price_candidates.parquet"
    names = ["nominal_candidate_" + key for key in ("open", "high", "low", "close")]
    data = ds.dataset(source).to_table(columns=["historical_symbol", "date"] + names,
               filter=ds.field("historical_symbol").isin([s[:-3] for s in price.columns])).to_pandas()
    data["date"] = pd.to_datetime(data.date)
    ohlc = {key: data.pivot(index="date", columns="historical_symbol", values="nominal_candidate_" + key)
            .rename(columns=lambda s: s + ".US").reindex(index=price.index, columns=price.columns)
            .rename_axis(columns=None).astype(float) for key in ("open", "high", "low", "close")}
    result = bensdorp_mrl_inputs(ohlc, price, blocked)
    pivot = pd.Timestamp("2024-12-31")
    later = price.copy(); later.loc[later.index > pivot] *= 7
    other = {key: frame.copy() for key, frame in ohlc.items()}
    for frame in other.values():
        frame.loc[frame.index > pivot] *= 7
    changed = bensdorp_mrl_inputs(other, later, blocked)
    compared = 0
    for key in result:
        pd.testing.assert_frame_equal(result[key].loc[:pivot], changed[key].loc[:pivot], check_exact=True)
        compared += result[key].loc[:pivot].size
    decision_mask = (price.index >= "2023-03-31") & (price.index < "2026-09-30")
    dates = price.index[decision_mask]
    assert len(dates) == 877
    entry = result["entry"].loc[dates]
    known = result["known"].loc[dates]
    invalid_stops = entry & (result["initial_stop"].loc[dates].le(0) | ~np.isfinite(result["initial_stop"].loc[dates]))
    assert not invalid_stops.to_numpy().any(), "Unsupported source stop; do not invent alternative"
    actual = entry.to_numpy()
    np.testing.assert_array_equal(np.isnan(result["entry_limit"].loc[dates]), ~actual)
    np.testing.assert_array_equal(np.isnan(result["initial_stop"].loc[dates]), ~actual)
    out = HERE / "runtime/inputs"
    out.mkdir(parents=True, exist_ok=False)
    counts = pd.DataFrame(dict(known_stocks=known.sum(axis=1), source_candidates=entry.sum(axis=1)))
    counts.to_csv(out / "daily_counts.csv")
    records = []
    for symbol in entry:
        for date in entry.index[entry[symbol]]:
            records.append(dict(decision=str(date.date()), symbol=symbol,
                                **{key: float(result[key].at[date, symbol]) for key in
                                   ("close", "sma150", "source_rsi3", "source_adx7", "atr_fraction10", "entry_limit", "initial_stop", "profit_target")}))
    pd.DataFrame(records).to_csv(out / "source_candidates.csv", index=False)
    for key, frame in result.items():
        frame.to_parquet(out / (key + ".parquet"), compression="zstd")
    years = [dict(year=int(year), input_candidate_stockdays=int(part.source_candidates.sum()),
                  days_with_candidates=int(part.source_candidates.gt(0).sum())) for year, part in counts.groupby(counts.index.year)]
    summary = dict(status="native_inputs_complete_execution_integration_pending", full_cached_sessions=len(price),
        stocks=495, original_account_decision_sessions=len(dates), full_stockday_grid=int(entry.size),
        known_stockdays=int(known.to_numpy().sum()), unknown_stockdays=int((~known).to_numpy().sum()),
        minimum_daily_known=int(known.sum(axis=1).min()), source_candidate_stockdays=int(actual.sum()),
        candidate_decision_days=int(entry.any(axis=1).sum()), distinct_candidate_symbols=int(entry.any(axis=0).sum()),
        daily_candidates_above_10=int(entry.sum(axis=1).gt(10).sum()), invalid_source_stop_proposals=int(invalid_stops.to_numpy().sum()),
        source_candidate_counts_are_not_trades=True, years=years, actual_future_prefix_cells_checked=compared,
        input_implementation_local_not_upstream=True, source_indicators_not_Wilder_ADX=True,
        input_and_source_checks_passed=7, native_factor_analysis_calls=0, new_registry_factors=0,
        native_accounts=0, actual_bench_rows=0, calendar_cagr=None, max_drawdown=None,
        remaining_gap=protocol["remaining_native_gap"], old_failures_preserved=True,
        production_eligible=False, independent_oos=False, goal_complete=False,
        source_price_return_basis_conditional=True, new_market_requests=0, new_dividend_action_requests=0)
    save(HERE / "results.json", summary)
    save(HERE / "prepared.json", dict(protocol_sha256=sha(HERE / "protocol.json"),
         financial_results_present=False, source_and_input_hashes=protocol["inputs"],
         output_hashes={str(p): sha(p) for p in out.iterdir() if p.is_file()}, prepare_sha256=sha(__file__)))
    print("PREPARED_MRL_SOURCE_INPUTS", summary, flush=True)


if __name__ == "__main__":
    main()
