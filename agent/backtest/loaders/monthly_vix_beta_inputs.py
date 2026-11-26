"""Lagged stock exposure to absolute Cboe VIX shocks, not trading returns.

The 20-session/min15/intercept specification follows pinned OpenSourceAP
ZZ2_betaVIX. This local input uses the previous calendar month's endpoint,
price-only stock returns and explicit unknowns. French publication by the
following month-end is a counterfactual assumption, not a certified feed.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from backtest.loaders.cboe_vix import _calendar, _available_at


def monthly_vix_beta_inputs(stock_returns, blocked, factors, vix, decisions, eligible,
                            *, cash_dividends_included, french_release_model):
    if cash_dividends_included is not False:
        raise ValueError('Explicit cash-dividend-excluded contract required')
    if french_release_model != 'prior_month_by_next_month_end_counterfactual':
        raise ValueError('Explicit counterfactual French publication model required')
    if not isinstance(stock_returns, pd.DataFrame) or stock_returns.empty or not stock_returns.columns.is_unique:
        raise ValueError('Unique nonempty return panels required')
    index, columns = stock_returns.index, stock_returns.columns
    _calendar(index)
    if not all(pd.api.types.is_numeric_dtype(t) for t in stock_returns.dtypes):
        raise ValueError('Numeric stock returns required')
    if (not isinstance(blocked, pd.DataFrame) or not blocked.index.equals(index)
            or not blocked.columns.equals(columns) or blocked.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(t) for t in blocked.dtypes)):
        raise ValueError('Aligned known boolean identity-boundary panel required')
    if (not isinstance(factors, pd.DataFrame) or not factors.index.equals(index)
            or list(factors.columns) != ['Mkt-RF', 'RF']
            or not all(pd.api.types.is_numeric_dtype(t) for t in factors.dtypes)):
        raise ValueError('Aligned numeric French market/RF columns required')
    required = {'vix_close', 'vix_previous_close', 'available_at', 'observation_known'}
    if (not isinstance(vix, pd.DataFrame) or not vix.index.equals(index) or not required <= set(vix)
            or vix.observation_known.isna().any() or not pd.api.types.is_bool_dtype(vix.observation_known)):
        raise ValueError('Aligned native Cboe VIX session table required')
    if not vix.available_at.equals(pd.Series(_available_at(index), index=index)):
        raise ValueError('Exact native modeled VIX availability required')
    if not vix.vix_previous_close.equals(vix.vix_close.shift(1)):
        raise ValueError('Exact preceding XNYS VIX close required')
    if (not isinstance(decisions, pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing
            or not decisions.isin(index).all()):
        raise ValueError('Unique ordered observed month-end decisions required')
    if (not isinstance(eligible, pd.DataFrame) or not eligible.index.equals(decisions)
            or not eligible.columns.equals(columns) or eligible.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes)):
        raise ValueError('Aligned boolean as-of eligibility required')
    calendar = xcals.get_calendar('XNYS', start=index[0]-pd.Timedelta(days=70),
        end=index[-1].to_period('M').end_time.normalize()+pd.Timedelta(days=7))
    beta = pd.DataFrame(np.nan, index=decisions, columns=columns)
    market_beta, intercept = beta.copy(), beta.copy()
    counts = pd.DataFrame(0, index=decisions, columns=columns, dtype=int)
    statuses = pd.DataFrame('ineligible', index=decisions, columns=columns)
    clear = ~(blocked | blocked.shift(1, fill_value=True))
    delta = vix.vix_close - vix.vix_previous_close
    vix_known = (vix.observation_known & vix.observation_known.shift(1, fill_value=False)
        & np.isfinite(delta) & vix.vix_close.gt(0) & vix.vix_previous_close.gt(0))
    windows = []
    for day in decisions:
        month = day.to_period('M')
        if day != calendar.sessions_in_range(month.start_time, month.end_time.normalize())[-1]:
            raise ValueError('Actual XNYS month-end decisions required')
        previous = month - 1
        end = calendar.sessions_in_range(previous.start_time, previous.end_time.normalize())[-1]
        position = calendar.sessions.get_loc(end)
        span = calendar.sessions[position-19:position+1]
        assert len(span) == 20 and span[-1] == end
        windows.append(dict(decision=str(day.date()), formation_end=str(end.date()),
            formation_start=str(span[0].date()), sessions=20))
        if not span.isin(index).all():
            statuses.loc[day, eligible.loc[day]] = 'incomplete_calendar_window'
            continue
        common = factors.loc[span]
        clock = calendar.session_close(day)
        known = (vix_known.loc[span] & vix.available_at.loc[span].le(clock)
            & np.isfinite(common).all(axis=1) & common.RF.gt(-1)
            & (common['Mkt-RF']+common.RF).gt(-1))
        for symbol in columns[eligible.loc[day]]:
            rr = stock_returns.loc[span, symbol]
            mask = known & clear.loc[span, symbol] & np.isfinite(rr) & rr.gt(-1)
            n = int(mask.sum()); counts.at[day, symbol] = n
            if n < 15:
                statuses.at[day, symbol] = 'fewer_than15_joint_pairs'
                continue
            x = np.column_stack((common.loc[mask, 'Mkt-RF'], delta.loc[span][mask]))
            y = (rr[mask]-common.loc[mask, 'RF']).to_numpy(dtype=float)
            mean, scale = x.mean(axis=0), x.std(axis=0, ddof=0)
            if (scale <= 0).any() or not np.isfinite(scale).all():
                statuses.at[day, symbol] = 'unidentified_design'
                continue
            design = np.column_stack((np.ones(n), (x-mean)/scale))
            singular = np.linalg.svd(design, compute_uv=False)
            if singular[-1] <= 0 or singular[0]/singular[-1] > 1e10:
                statuses.at[day, symbol] = 'unidentified_design'
                continue
            coefficients = np.linalg.lstsq(design, y, rcond=None)[0]
            slopes = coefficients[1:]/scale
            if not np.isfinite(slopes).all():
                statuses.at[day, symbol] = 'nonfinite_fit'
                continue
            market_beta.at[day, symbol], beta.at[day, symbol] = slopes
            intercept.at[day, symbol] = coefficients[0]-float(slopes@mean)
            statuses.at[day, symbol] = 'known_counterfactual_publication'
    return dict(beta=beta, market_beta=market_beta, intercept=intercept, joint_observations=counts,
        status=statuses, selection_eligible=eligible & beta.notna(), windows=windows,
        historical_firstseen_certified=False, french_publication_certified=False)
