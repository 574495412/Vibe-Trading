"""Reconstruct a research proxy from already closed/disclosed components.

An archived formation snapshot's clock is preserved. It is never claimed to
have arrived earlier. This separate opt-in reader computes a new conditional
close-time value; historical feed first-seen is not certified.
"""
from copy import deepcopy
from functools import lru_cache
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.industry_peer_inputs import _clock,_positive,admit_reported_market_proxy


@lru_cache(maxsize=128)
def _actual_close(source_date):
    day=pd.Timestamp(source_date).normalize()
    cal=xcals.get_calendar('XNYS',start=day-pd.Timedelta(days=7),end=day+pd.Timedelta(days=7))
    return cal.session_close(day)if cal.is_session(day)else None


def reconstruct_reported_proxy_at_close(row,*,symbol,asof,source_date,nominal_quote,quote_session):
    now=_clock(asof);day=pd.Timestamp(source_date).normalize()
    if day.tzinfo is not None or pd.Timestamp(quote_session)!=day:
        raise ValueError('Explicit same-session completed-close quote required')
    if _actual_close(str(day.date()))!=now:
        raise ValueError('Exact actual XNYS completed close required')
    unknown=dict(status='UNKNOWN',reason='missing_source_formation_snapshot',value=None,
                 exact_current_market_equity_certified=False,historical_firstseen_certified=False)
    if not row:return unknown
    original=_clock(row['asof'])
    unknown['original_snapshot_at']=original.isoformat()
    if not now<=original<=now+pd.Timedelta(minutes=5):
        return dict(unknown,reason='unsupported_original_formation_clock')
    admitted=admit_reported_market_proxy(row,symbol=symbol,asof=original,source_date=source_date,nominal_quote=nominal_quote)
    if admitted['status']!='KNOWN_REPORTED_MARKET_PROXY':return dict(unknown,reason=admitted['reason'])
    # This is the essential no-lookahead condition; do not select older shares
    # if the formation snapshot's selected disclosure was not yet available.
    if _clock(row['reported_shares']['available_at'])>now:
        return dict(unknown,reason='selected_shares_not_available_at_close')
    quantity=_positive(row['rolled_shares']['value']);quote=_positive(nominal_quote)
    rebuilt=deepcopy(row)
    rebuilt['asof']=now.isoformat()
    rebuilt['market_value_proxy']=str(quantity*quote)
    result=admit_reported_market_proxy(rebuilt,symbol=symbol,asof=now,source_date=source_date,nominal_quote=nominal_quote)
    return dict(result,original_snapshot_at=original.isoformat(),
        reconstructed_from_original_components=True,historical_firstseen_certified=False,
        original_snapshot_not_relabelled=True)
