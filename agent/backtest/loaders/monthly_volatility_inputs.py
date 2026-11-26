"""Prepare dated daily regression moments for monthly equity risk factors."""
from pathlib import Path
import csv
import io
import re
import zipfile

import exchange_calendars as xcals
import numpy as np
import pandas as pd


def read_french_daily(path, *, expected_vintage):
    """Read the publisher's daily FF3/RF archive as decimal returns."""
    member = 'F-F_Research_Data_Factors_daily.csv'
    with zipfile.ZipFile(Path(path)) as archive:
        if archive.namelist() != [member]:
            raise ValueError('Unexpected daily French FF3 archive members')
        source = archive.read(member).decode('utf-8-sig')
    if f'using the {expected_vintage} CRSP database' not in source:
        raise ValueError('Unexpected daily French FF3 source vintage')
    rows = list(csv.reader(io.StringIO(source)))
    headers = [i for i, row in enumerate(rows) if [s.strip() for s in row] == ['', 'Mkt-RF', 'SMB', 'HML', 'RF']]
    if len(headers) != 1:
        raise ValueError('Expected exactly one daily FF3 header')
    daily = [row for row in rows[headers[0]+1:] if row and re.fullmatch(r'\d{8}', row[0].strip())]
    if not daily or any(len(row) != 5 for row in daily):
        raise ValueError('Invalid daily French FF3 rows')
    dates = pd.to_datetime([row[0].strip() for row in daily], format='%Y%m%d')
    if not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError('Duplicate or unordered daily French FF3 date')
    returns = pd.DataFrame([row[1:] for row in daily], index=dates, columns=['Mkt-RF','SMB','HML','RF'], dtype=float)
    return returns.mask(returns.isin([-99.99, -999]) | ~np.isfinite(returns)) / 100


def session_returns(close, *, market, nonordinary_actions=(), segments=None, verified_closures=()):
    """Compute no-fill simple returns on a complete market grid.

    The caller may provide dates of independently verified market-wide
    closures absent from the calendar package. A nonordinary action censors
    its entire month, and a segment change invalidates the endpoint return.
    """
    if (not isinstance(close, pd.DataFrame) or close.empty or not close.columns.is_unique
            or not isinstance(close.index, pd.DatetimeIndex) or close.index.tz is not None
            or not close.index.is_unique or not close.index.is_monotonic_increasing):
        raise ValueError('Require unique stocks and ordered local session labels')
    start = close.index[0].to_period('M').start_time
    end = close.index[-1].to_period('M').end_time.normalize()
    cal = xcals.get_calendar(market, start=start-pd.Timedelta(days=7), end=end+pd.Timedelta(days=7))
    sessions = cal.sessions_in_range(start, end)
    closures = pd.DatetimeIndex(verified_closures)
    if not closures.is_unique or not closures.isin(sessions).all() or closures.isin(close.index).any():
        raise ValueError('Verified closures must be calendar sessions without observed bars')
    sessions = sessions.difference(closures)
    if not close.index.equals(sessions):
        raise ValueError('Require all sessions of each complete local month')
    returns = close.where(np.isfinite(close) & close.gt(0)).pct_change(fill_method=None)
    returns = returns.where(np.isfinite(returns))
    if segments is not None:
        if not segments.index.equals(close.index) or not segments.columns.equals(close.columns):
            raise ValueError('Segment axes must match research prices exactly')
        returns = returns.where(segments.ge(0) & segments.eq(segments.shift()))
    periods = close.index.to_period('M')
    censored = set()
    for event in nonordinary_actions:
        symbol = event['symbol']
        month = pd.Timestamp(event['date']).to_period('M')
        if event['kind'] != 'dividend' and symbol in close and month in periods:
            returns.loc[periods == month, symbol] = np.nan
            censored.add((symbol,str(month)))
    return returns, sorted(censored)


def lagged_monthly_moments(returns, regressors, decisions, *, include_skewness=False):
    """Return prior month's sample total variance and explained variance.

    Regressors are common to the market. Demeaning includes an intercept and QR
    projects on the centered regressor space. Both moments use exactly n-1.
    Missing sessions, singular designs and incomplete stock windows stay unknown.
    Optional skewness is the population third central moment divided by the
    population second central moment to power 3/2 (Polars' default bias=True).
    Degenerate total or numerically zero residual variation remains unknown.
    The default return contract and variance calculations are unchanged.
    """
    if not regressors.index.equals(returns.index) or not regressors.columns.is_unique:
        raise ValueError('Regressors must share the return calendar')
    if regressors.shape[1] not in (1, 3):
        raise ValueError('Require one market regressor or the three FF3 regressors')
    if (not isinstance(decisions, pd.DatetimeIndex) or not decisions.is_unique
            or not decisions.is_monotonic_increasing or not decisions.isin(returns.index).all()
            or not decisions.to_period('M').is_unique):
        raise ValueError('Decisions must be unique, increasing market month ends')
    periods = returns.index.to_period('M')
    if any(decision != returns.index[periods == decision.to_period('M')][-1] for decision in decisions):
        raise ValueError('Decision must be the final market session of its calendar month')
    total = pd.DataFrame(np.nan, index=decisions, columns=returns.columns)
    explained = total.copy()
    if include_skewness:
        total_skewness, residual_skewness = total.copy(), total.copy()
    coverage = []
    for day in decisions:
        month = day.to_period('M') - 1
        rows = periods == month
        x = regressors.loc[rows].to_numpy(dtype=float)
        y = returns.loc[rows].to_numpy(dtype=float)
        accepted = np.isfinite(y).all(axis=0)
        status = 'ok'
        if len(x) < 15:
            status = 'fewer_than_15_sessions'
        elif not np.isfinite(x).all():
            status = 'missing_regressor_session'
        else:
            xc = x - x.mean(axis=0)
            design = np.column_stack((np.ones(len(x)), xc))
            singular = np.linalg.svd(design, compute_uv=False)
            if singular[-1] <= 0 or singular[0]/singular[-1] > 1e10:
                status = 'singular_or_ill_conditioned'
        if status == 'ok':
            yc = y[:, accepted]
            yc = yc - yc.mean(axis=0)
            q, _ = np.linalg.qr(xc, mode='reduced')
            total.loc[day, accepted] = np.sum(yc**2, axis=0) / (len(x)-1)
            explained.loc[day, accepted] = np.sum((q.T @ yc)**2, axis=0) / (len(x)-1)
            if include_skewness:
                residual = yc - q @ (q.T @ yc)
                # Recenter residual rounding before taking its third moment.
                residual -= residual.mean(axis=0)
                t2 = np.mean(yc**2, axis=0)
                r2 = np.mean(residual**2, axis=0)
                span = np.ptp(y[:, accepted], axis=0)
                magnitude = np.max(np.abs(y[:, accepted]), axis=0)
                usable = (t2 > 0) & (span > 16 * np.finfo(float).eps * magnitude)
                residual_usable = usable & (r2 > 256 * np.finfo(float).eps * t2)
                with np.errstate(divide='ignore', invalid='ignore'):
                    total_skewness.loc[day, accepted] = np.where(
                        usable, np.mean(yc**3, axis=0) / t2**1.5, np.nan)
                    residual_skewness.loc[day, accepted] = np.where(
                        residual_usable, np.mean(residual**3, axis=0) / r2**1.5, np.nan)
        coverage.append(dict(decision=str(day.date()), formation_month=str(month), sessions=len(x),
                             status=status, complete_stock_windows=int(accepted.sum()) if status=='ok' else 0))
    output = {'prior_total_variance':total,'prior_explained_variance':explained}
    if include_skewness:
        output.update(prior_total_skewness=total_skewness, prior_residual_skewness=residual_skewness)
    return output, coverage
