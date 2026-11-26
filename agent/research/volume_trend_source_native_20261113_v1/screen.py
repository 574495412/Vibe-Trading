"""Registry and actual factor_analysis screening; no account simulation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from src.factors.registry import Registry
from src.quantlib.monthly_volume_trend import volume_trend_components
from src.tools.factor_analysis_tool import FactorAnalysisTool

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    protocol = read(HERE / "protocol.json")
    frozen = read(HERE / "implementation_freeze.json")
    for path, digest in {**protocol["inputs"], **frozen["hashes"]}.items():
        assert sha(path) == digest, path
    output = HERE / "runtime"
    output.mkdir(exist_ok=False)
    volume = pd.read_csv(frozen["monthly_volume"], index_col=0, float_precision="round_trip")
    periods = pd.PeriodIndex(volume.index, freq="M")
    cal = xcals.get_calendar("XNYS", start="2019-12-01", end="2026-11-01")
    volume.index = pd.DatetimeIndex([cal.sessions_in_range(p.start_time, p.end_time.normalize())[-1] for p in periods])
    baseline = pd.read_csv(frozen["baseline"], index_col=0, parse_dates=True, float_precision="round_trip")
    dates, symbols = baseline.index, baseline.columns
    volume = volume.reindex(columns=symbols)
    eligible = baseline.notna().reindex(index=volume.index, fill_value=False)
    registry = Registry()
    factor_id = protocol["factor_id"]
    raw_full = registry.compute(factor_id, dict(volume=volume, selection_eligible=eligible))
    raw = raw_full.reindex(dates)
    assert len(dates) == 42 and len(symbols) == 495 and not raw.where(baseline.isna()).notna().any().any()
    raw.to_csv(output / "raw_volume_trend.csv")
    volume.to_csv(output / "monthly_share_volume.csv")
    parts = volume_trend_components(volume)
    checks, max_error = 0, 0.
    for day in dates:
        end = volume.index.get_loc(day)
        window = volume.iloc[max(0, end - 59):end + 1]
        for symbol in symbols:
            y = window[symbol].dropna()
            assert len(y) == parts["finite_months"].at[day, symbol]
            if len(y) < 30 or y.mean() <= 0:
                assert pd.isna(parts["slope"].at[day, symbol])
                continue
            # Independent centered least-squares scalar sums,not targets/NAV.
            x = np.array([p.ordinal for p in y.index.to_period("M")], dtype=float)
            xbar = sum(float(v) for v in x) / len(x)
            ybar = sum(float(v) for v in y) / len(y)
            expected = sum((float(a)-xbar)*(float(b)-ybar) for a,b in zip(x,y,strict=True)) / sum((float(a)-xbar)**2 for a in x)
            observed = parts["slope"].at[day, symbol]
            error = abs(expected - observed)
            assert np.isclose(expected, observed, rtol=1e-10, atol=1e-5), (day, symbol)
            max_error = max(max_error, error)
            checks += 1
    cutoff = dates[21]
    changed = volume.copy()
    changed.loc[changed.index > cutoff] *= 101
    pd.testing.assert_frame_equal(raw_full.loc[:cutoff], registry.compute(factor_id, dict(volume=changed, selection_eligible=eligible)).loc[:cutoff], check_exact=True)
    pd.testing.assert_frame_equal(raw_full.loc[:cutoff], registry.compute(factor_id, dict(volume=volume.loc[:cutoff], selection_eligible=eligible.loc[:cutoff])), check_exact=True)
    peers, skipped = [], []
    for filename in frozen["peer_files"]:
        data = pd.read_csv(filename, index_col=0, float_precision="round_trip")
        try:
            data.index = pd.to_datetime(data.index)
        except (ValueError, TypeError):
            skipped.append(dict(path=filename, reason="non_datetime_index"))
            continue
        if not data.index.is_unique:
            skipped.append(dict(path=filename, reason="duplicate_index"))
            continue
        aligned = data.reindex(index=dates, columns=symbols).apply(pd.to_numeric, errors="coerce")
        shared = (raw.notna() & aligned.notna()).sum(axis=1)
        correlation = raw.corrwith(aligned, axis=1, method="pearson").where(shared >= 30).dropna()
        if len(correlation) < 20:
            skipped.append(dict(path=filename, reason="fewer_than20matched_dates"))
            continue
        peers.append(dict(path=filename, dates=len(correlation), mean_abs_pearson=float(correlation.abs().mean()), mean_pearson=float(correlation.mean())))
    peers.sort(key=lambda row: -row["mean_abs_pearson"])
    duplicate = any(row["mean_abs_pearson"] > .99 for row in peers)
    save(output / "deduplication.json", dict(checked_before_any_account=True, compared=peers, skipped=skipped, duplicate=duplicate, all_registered_factors_not_claimed=True))
    labels = pd.read_csv(frozen["labels"], index_col=0, parse_dates=True, float_precision="round_trip")
    assert labels.index.equals(dates) and labels.columns.equals(symbols)
    receipts = []
    for label, subset in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = output / label
        folder.mkdir()
        raw.loc[subset].where(labels.loc[subset].notna()).to_csv(folder / "factor.csv")
        labels.loc[subset].to_csv(folder / "returns.csv")
        response = json.loads(FactorAnalysisTool().execute(factor_csv=str(folder / "factor.csv"), return_csv=str(folder / "returns.csv"), output_dir=str(folder / "analysis"), n_groups=5))
        receipts.append(dict(split=label, result=response))
        save(output / "factor_receipts.json", receipts)
        assert response["status"] == "ok", response
    summary = read(output / "all/analysis/ic_summary.json")
    save(HERE / "registry_metadata.json", registry.get(factor_id).meta)
    save(HERE / "screen_results.json", dict(
        raw_ic_summary=summary, actual_native_factor_analysis_calls=3,
        known_by_decision={str(d.date()): int(raw.loc[d].notna().sum()) for d in dates},
        independent_OLS_cells_checked=checks, max_absolute_slope_error=max_error,
        real_future_perturbation_and_truncation_exact=True,
        raw_finite_cells=int(raw.notna().to_numpy().sum()), peer_panels_compared=len(peers),
        shared_support_duplicate=duplicate, accounts_run=0, actual_benches=0,
        independent_oos=False, goal_complete=False,
    ))
    print("NATIVE_VOLUME_TREND_SCREEN", summary, "peers", len(peers), "duplicate", duplicate, flush=True)


if __name__ == "__main__":
    main()
