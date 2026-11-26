"""Completed raw-SPY daily variance and native VIX monthly variance proxy.

This local input extension supplies data/knowledge/clocks only. It computes no
budget, stock score, order, variance-swap payoff or account return.
"""
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar, vix_inputs_at_open


def monthly_variance_gap_inputs(spy_close, prepared_vix, decisions, execution_sessions):
    """Return completed monthly IV-minus-daily-RV observations at next opens.

    IV=(VIX_points/100)^2/12; RV=sum(log(C[u]/C[previous_session])^2),
    with every actual session in the completed month and its preceding close.
    Decimal variance units are used; unknown inputs never imply a risk budget.
    """
    if (not isinstance(spy_close, pd.Series) or not isinstance(prepared_vix, pd.DataFrame)
            or not prepared_vix.columns.is_unique
            or not spy_close.index.equals(prepared_vix.index)):
        raise ValueError('Exact aligned SPY and native VIX source axes required')
    _calendar(spy_close.index)
    _calendar(execution_sessions)
    if (not isinstance(decisions, pd.DatetimeIndex) or decisions.empty
            or decisions.tz is not None or decisions.hasnans
            or not decisions.is_unique or not decisions.is_monotonic_increasing
            or not decisions.equals(decisions.normalize())
            or not decisions.isin(spy_close.index).all()):
        raise ValueError('Ordered actual completed monthly decisions required')
    calendar = xcals.get_calendar('XNYS',
        start=min(spy_close.index[0],decisions[0]).to_period('M').start_time-pd.Timedelta(days=14),
        end=max(spy_close.index[-1],execution_sessions[-1]).to_period('M').end_time.normalize()+pd.Timedelta(days=14))
    next_sessions = pd.DatetimeIndex([calendar.next_session(day) for day in decisions])
    if not next_sessions.isin(execution_sessions).all():
        raise ValueError('Every decision requires its exact next-XNYS execution session')
    for decision in decisions:
        month = decision.to_period('M')
        expected = calendar.sessions_in_range(month.start_time,month.end_time.normalize())
        if decision != expected[-1]:
            raise ValueError('Exact completed XNYS calendar month end required')
    # The owning VIX adapter receives the full execution grid, never a sparse
    # monthly subset. Values/clocks after the final requested decision are not
    # inputs to this call, including when its execution grid extends farther.
    vix_prefix = prepared_vix.loc[:decisions[-1]].copy()
    aligned = vix_inputs_at_open(vix_prefix,execution_sessions)
    rows = []
    for decision, execution in zip(decisions,next_sessions,strict=True):
        observation = aligned.loc[execution]
        if observation.source_session != decision:
            raise ValueError('Exact immediately preceding VIX source session required')
        month = decision.to_period('M')
        sessions = calendar.sessions_in_range(month.start_time,month.end_time.normalize())
        prior = calendar.previous_session(sessions[0])
        window = pd.DatetimeIndex([prior,*sessions])
        values = spy_close.reindex(window).to_numpy(dtype=float,na_value=np.nan)
        prices_known = np.isfinite(values) & (values>0)
        returns = np.full(len(sessions),np.nan)
        with np.errstate(divide='ignore',invalid='ignore',over='ignore',under='ignore'):
            np.divide(values[1:],values[:-1],out=returns,
                      where=prices_known[1:] & prices_known[:-1])
            returns = np.log(returns)
        valid_returns = np.isfinite(returns)
        count = int(valid_returns.sum())
        issues = []
        full_window = window.isin(spy_close.index).all()
        if not full_window:
            issues.append('incomplete_spy_month_or_prior_close')
        elif not prices_known.all() or not valid_returns.all():
            issues.append('invalid_spy_month_prices')
        rv = float(math.fsum(float(value)**2 for value in returns)) if full_window and prices_known.all() and valid_returns.all() else math.nan
        flag = observation.observation_known
        vix_known = pd.notna(flag) and bool(flag)
        point = float(observation.vix_close) if vix_known and pd.notna(observation.vix_close) else math.nan
        if not vix_known or not math.isfinite(point) or point<=0:
            point = math.nan
            issues.append('unknown_vix_observation:'+str(observation.reason))
        iv = (point/100.)**2/12 if math.isfinite(point) else math.nan
        spy_available = calendar.session_close(decision)+pd.Timedelta(hours=1)
        vix_available = observation.available_at
        execution_at = calendar.session_open(execution)
        joint = max(spy_available,vix_available) if pd.notna(vix_available) else pd.NaT
        if pd.isna(joint) or not joint<execution_at:
            issues.append('joint_observation_not_before_execution')
        known = not issues and math.isfinite(iv) and math.isfinite(rv)
        rows.append(dict(execution=execution,decision=decision,source_session=observation.source_session,
            vixpoint=point,iv=iv,rv=rv,variance_gap=iv-rv if known else math.nan,
            observation_known=bool(known),reason='known' if known else ';'.join(issues),
            spy_available_at=spy_available,vix_available_at=vix_available,
            joint_available_at=joint,execution_at=execution_at,rv_session_count=count))
    return pd.DataFrame(rows).set_index('execution')
