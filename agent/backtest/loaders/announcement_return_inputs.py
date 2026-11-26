"""Local SEC-date/price-only adaptation of pinned AnnouncementReturn inputs.

The kernel sums four daily stock returns and four daily French market returns
over [-2,+1]. Source comments/SignalDoc have different windows; see the .md.
This module owns inputs and event admission, not funded strategy performance.
"""
from __future__ import annotations

import math
import re

import exchange_calendars as xcals
import numpy as np
import pandas as pd


def announcement_return_inputs(close, market_returns, issuer_records, decisions, unit_events):
    """Select latest completed SEC2.02 event and retain at most six month lags.

    Acceptances are consumed in the supplied timezone and buffered one hour.
    They are not certified initial earnings release dates or feed timestamps.
    Latest completed missing/invalid price input stays unknown, without rescue.
    """
    if (not isinstance(close,pd.DataFrame) or close.empty
            or not isinstance(close.index,pd.DatetimeIndex) or close.index.tz is not None
            or close.index.hasnans or not close.index.is_unique or not close.index.is_monotonic_increasing
            or not close.columns.is_unique):
        raise ValueError('Unique ordered naive stock price session labels required')
    cal=xcals.get_calendar('XNYS',start=close.index[0]-pd.Timedelta(days=40),
        end=close.index[-1]+pd.Timedelta(days=40))
    if not close.index.equals(cal.sessions_in_range(close.index[0],close.index[-1])):
        raise ValueError('Complete XNYS price session grid required')
    if (not isinstance(market_returns,pd.Series) or not market_returns.index.equals(close.index)
            or not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(close.index).all()):
        raise ValueError('Aligned market-return sessions and ordered observed decisions required')
    for day in decisions:
        month=cal.sessions_in_range(day.to_period('M').start_time,day.to_period('M').end_time.normalize())
        if day!=month[-1]:raise ValueError('Actual XNYS month-end decisions required')
    if set(issuer_records)-set(close.columns):
        raise ValueError('SEC identity symbols must be price columns')
    units={}
    for event in unit_events:
        day=pd.Timestamp(event['date'])
        if pd.isna(day) or day.tzinfo is not None or day!=day.normalize():
            raise ValueError('Explicit dated unit events required')
        units.setdefault(event['symbol'],[]).append(day)
    windows={};skipped=[]
    for symbol,item in issuer_records.items():
        cik=item['issuer_cik']
        if not isinstance(cik,str)or not re.fullmatch(r'\d{10}',cik):
            raise ValueError('Exact issuer CIK required')
        seen={};found=[]
        for row in item['rows']:
            if row.get('form')!='8-K' or '2.02' not in [x.strip()for x in (row.get('items')or'').split(',')]:continue
            accession=row.get('accessionNumber')
            if not isinstance(accession,str)or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession):
                raise ValueError('Exact SEC accession required')
            acceptance=pd.Timestamp(row.get('acceptanceDateTime'))
            if pd.isna(acceptance)or acceptance.tzinfo is None:
                raise ValueError('Known timezone-aware SEC acceptance required')
            acceptance=acceptance.tz_convert('UTC');known=acceptance+pd.Timedelta(hours=1)
            if accession in seen:
                if seen[accession]!=acceptance:raise ValueError('Conflicting accession clocks')
                continue
            seen[accession]=acceptance
            anchor_date=acceptance.tz_convert('America/New_York').tz_localize(None).normalize()
            anchor=int(close.index.searchsorted(anchor_date))
            if anchor<3 or anchor+1>=len(close.index):
                skipped.append(dict(symbol=symbol,accession=accession,reason='outside_complete_quote_calendar'))
                continue
            end=cal.session_close(close.index[anchor+1])
            found.append(dict(symbol=symbol,issuer_cik=cik,accession=accession,
                acceptance_at=acceptance.isoformat(),known_at=known.isoformat(),
                legacy_report_date=row.get('reportDate'),anchor=str(close.index[anchor].date()),
                source_return_dates=[str(d.date())for d in close.index[anchor-2:anchor+2]],
                source_price_dates=[str(d.date())for d in close.index[anchor-3:anchor+2]],
                window_close_at=end.isoformat()))
        windows[symbol]=found
    fields={name:pd.DataFrame(np.nan,index=decisions,columns=close.columns)
        for name in ['announcement_stock_return_sum','announcement_market_return_sum']}
    ledger=[]
    for day in decisions:
        cutoff=cal.session_close(day);period=day.to_period('M')
        for symbol in close.columns:
            proof=dict(decision=str(day.date()),symbol=symbol,decision_at=cutoff.isoformat(),
                status='unknown',reason='no_completed_event_within_six_calendar_month_lags')
            candidates=[]
            for event in windows.get(symbol,[]):
                end=pd.Timestamp(event['window_close_at']);known=pd.Timestamp(event['known_at'])
                age=period.ordinal-end.tz_convert('America/New_York').tz_localize(None).to_period('M').ordinal
                if known<=cutoff and end<=cutoff and 0<=age<=6:
                    candidates.append((end,known,event['accession'],age,event))
            if candidates:
                _,_,_,age,event=max(candidates,key=lambda x:x[:3]);proof.update(event,calendar_month_lag=age)
                price_dates=pd.to_datetime(event['source_price_dates']);return_dates=pd.to_datetime(event['source_return_dates'])
                prices=close.loc[price_dates,symbol].to_numpy(dtype=float)
                market=market_returns.loc[return_dates].to_numpy(dtype=float)
                if any(price_dates[0]<=d<=price_dates[-1]for d in units.get(symbol,[])):
                    proof['reason']='crossed_known_unit_event'
                elif not np.isfinite(prices).all()or(prices<=0).any():
                    proof['reason']='missing_or_invalid_event_price'
                elif not np.isfinite(market).all()or(market<=-1).any():
                    proof['reason']='missing_or_invalid_market_return'
                else:
                    stock=prices[1:]/prices[:-1]-1.
                    if not np.isfinite(stock).all():
                        proof['reason']='nonfinite_stock_return'
                    else:
                        stock_sum=math.fsum(map(float,stock));market_sum=math.fsum(map(float,market))
                        fields['announcement_stock_return_sum'].at[day,symbol]=stock_sum
                        fields['announcement_market_return_sum'].at[day,symbol]=market_sum
                        proof.update(status='known',reason=None,stock_return_sum=stock_sum,market_return_sum=market_sum)
            ledger.append(proof)
    return dict(panel=fields,ledger=ledger,event_windows=windows,skipped_events=skipped,
        return_offsets=[-2,1],return_count=4,price_count=5,calendar_month_carry_lags=6,
        initial_earnings_date_replication=False,feed_firstseen_certified=False)
