"""Cached source admission -> completed native window/moment inputs, no NAV."""

from collections import Counter
import math
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha
from backtest.loaders.sec_material_agreements import build_agreement_corpus, agreement_response_windows, agreement_source_coverage
from backtest.loaders.macro_response_windows import prepared_response_endpoints
from src.factors.registry import Registry
from src.quantlib.event_response_history import completed_response_moments


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    p = read(HERE / "protocol.json")
    for path, digest in p["inputs"].items():
        assert sha(path) == digest, path
    parent = read(p["parent_prepared"])["markets"]["US"]
    dates = pd.DatetimeIndex(parent["calendars"]["monthly"]["decisions"])
    clocks = read(p["decision_clocks"])
    cutoffs = pd.Series([pd.Timestamp(clocks[str(d.date())]["asof"]) for d in dates], index=dates)
    source = Path(p["primary_feature_inputs"])
    price = panel(source / "price.csv")
    mask = panel(source / "nonordinary.csv")
    assert price.index.equals(mask.index) and price.columns.equals(mask.columns) and not mask.isna().any().any()
    assert all(pd.api.types.is_bool_dtype(dtype) for dtype in mask.dtypes)
    market_path = HERE.parent / "source_strategy_rd_20261106_v1/inputs/SPY.US.csv"
    market = panel(market_path).close.reindex(price.index)
    cal = xcals.get_calendar("XNYS", start=price.index[0], end=price.index[-1])
    assert price.index.equals(cal.sessions_in_range(price.index[0], price.index[-1]))
    closes = cal.schedule.close.reindex(price.index)
    assert (pd.DatetimeIndex(cutoffs) >= pd.DatetimeIndex(closes.reindex(dates))).all()
    dependencies = dict(p["inputs"])
    for path in [source / "price.csv", source / "nonordinary.csv", market_path]:
        dependencies[str(path)] = sha(path)
    prior_receipt = read(p["nt_source_receipt"])
    members = read(p["issuer_plan"])["issuer_members"]
    arrays = {name: pd.DataFrame(np.nan, index=dates, columns=price.columns)
              for name in ["weighted_sum", "weight_sum", "complete_windows"]}
    summaries, snapshots, response_rows = [], [], []
    metadata_counts = Counter()
    windows_count = scalar_price_checks = scalar_moment_checks = source_rows = 0
    registry = Registry()

    def cached(path):
        receipt_path = Path(str(path) + ".receipt.json")
        assert str(path) in prior_receipt["dependencies"]
        r = read(receipt_path)
        assert r["status"] == "CAPTURED" and r["http_status"] == 200 and r["sha256"] == sha(path) == prior_receipt["dependencies"][str(path)]
        assert r["url"] == "https://data.sec.gov/submissions/" + ("CIK" + path.parent.name + ".json" if path.name == "submissions.json" else path.name)
        dependencies[str(path)] = r["sha256"]
        dependencies[str(receipt_path)] = sha(receipt_path)
        return read(path)

    for cik, aliases in sorted(members.items()):
        symbols = [s + ".US" for s in aliases if s + ".US" in price]
        if not symbols:
            continue
        path = Path(p["sec_raw_root"]) / cik / "submissions.json"
        submissions = cached(path)
        archives = {r["name"]: cached(path.parent / r["name"]) for r in submissions["filings"].get("files", [])
                    if r["filingTo"] >= p["parameters"]["source_bounds"][0] and r["filingFrom"] <= p["parameters"]["source_bounds"][1]}
        corpus = build_agreement_corpus(submissions, archives, cik=cik, coverage_start="2022-01-01", coverage_end="2026-09-30")
        source_rows += corpus["source_rows"]
        metadata_counts.update(r["status"] for r in corpus["chunks"])
        admitted = agreement_response_windows(corpus, closes, cutoffs)
        windows = admitted["windows"]
        coverage = agreement_source_coverage(corpus, cutoffs)
        ends = pd.DatetimeIndex([w["sessions"][-1] for w in windows])
        for symbol in symbols:
            if windows:
                endpoint = prepared_response_endpoints(price[[symbol]], market, ends,
                    [dict(decision=w["sessions"][-1], sessions=w["sessions"]) for w in windows], event_mask=mask[[symbol]])
                responses = registry.compute("core_completed_window_excess_return", endpoint["panel"])
            else:
                responses = pd.DataFrame(index=ends, columns=[symbol], dtype=float)
            # Direct scalar arithmetic on all four actual source closes,
            # independently of the native endpoint constructor/Registry.
            for window in windows:
                span = pd.DatetimeIndex(window["sessions"])
                stock, benchmark = price[symbol].reindex(span), market.reindex(span)
                good = all(math.isfinite(v) and v > 0 for v in [*stock, *benchmark]) and not any(mask[symbol].reindex(span))
                observed = responses.at[span[-1], symbol]
                if good:
                    expected = float(stock.iloc[-1] / stock.iloc[0] - benchmark.iloc[-1] / benchmark.iloc[0])
                    assert abs(observed - expected) < 1e-12
                else:
                    assert pd.isna(observed)
                scalar_price_checks += len(span)
                response_rows.append(dict(symbol=symbol, cik=cik, first_session=str(span[0].date()),
                    last_session=str(span[-1].date()), available_at=window["available_at"], completion_at=window["completion_at"],
                    source_accessions=window["source_accessions"], response=float(observed) if pd.notna(observed) else None))
            moments = completed_response_moments(responses, windows, cutoffs, lookback_days=365)["panel"]
            for number, (day, cutoff) in enumerate(cutoffs.items()):
                eligible = [w for w in windows if cutoff-pd.Timedelta(days=365) <= pd.Timestamp(w["available_at"]) <= pd.Timestamp(w["completion_at"]) <= cutoff]
                values = [float(responses.at[pd.Timestamp(w["sessions"][-1]), symbol]) for w in eligible]
                finite = [v for v in values if math.isfinite(v)]
                assert moments["complete_windows"].at[day, symbol] == len(finite)
                assert abs(moments["unweighted_sum"].at[day, symbol] - math.fsum(finite)) < 1e-12
                known = bool(coverage.iloc[number].source_coverage_known) and len(finite) == len(values)
                for name in arrays:
                    arrays[name].at[day, symbol] = moments[name].at[day, symbol] if known else np.nan
                snapshots.append(dict(symbol=symbol, cik=cik, decision=str(day.date()),
                    source_coverage_known=bool(coverage.iloc[number].source_coverage_known),
                    bad_source_chunks=coverage.iloc[number].bad_source_chunks,
                    unknown_source_accessions=coverage.iloc[number].unknown_source_accessions,
                    completed_windows=len(eligible), priced_windows=len(finite),
                    all_observed_completed_windows_priced=len(finite)==len(values),
                    preliminary_feature_support=known and len(finite)>=2))
                scalar_moment_checks += 1
        windows_count += len(windows)
        summaries.append(dict(**corpus, symbols=symbols, window_manifest=admitted))
    out = HERE / "runtime/inputs"
    out.mkdir(exist_ok=False)
    for name, values in arrays.items():
        values.to_csv(out / (name + ".csv"))
    save(out / "corpora.json", summaries)
    save(out / "snapshots.json", snapshots)
    save(out / "event_responses.json", response_rows)
    for file in list(HERE.glob("*.py")) + [ROOT / n for n in [
        "agent/backtest/loaders/sec_material_agreements.py", "agent/backtest/loaders/sec_nt_filings.py",
        "agent/backtest/loaders/filing_windows.py", "agent/backtest/loaders/macro_response_windows.py",
        "agent/src/quantlib/event_response_history.py", "agent/src/factors/zoo/core/completed_window_excess_return.py",
        "agent/src/factors/zoo/core/weighted_completed_response.py"]]:
        dependencies[str(file)] = sha(file)
    save(out / "receipt.json", dict(status="complete", issuers=len(summaries), issuer_stock_decisions=len(snapshots),
        raw_source_rows=source_rows, source_metadata_status_counts=dict(metadata_counts), distinct_issuer_windows=windows_count,
        scalar_source_close_checks=scalar_price_checks, scalar_moment_checks=scalar_moment_checks,
        preliminary_supported_cells=sum(r["preliminary_feature_support"] for r in snapshots),
        dependencies=dependencies, native_factor_analysis_calls=0, native_accounts=0,
        new_sec_requests=0, new_market_requests=0, new_dividend_requests=0, new_corporate_action_requests=0))
    print("AGREEMENT_INPUTS_COMPLETE", len(summaries), "issuers", len(snapshots), "states", windows_count, "windows", flush=True)


if __name__ == "__main__":
    main()
