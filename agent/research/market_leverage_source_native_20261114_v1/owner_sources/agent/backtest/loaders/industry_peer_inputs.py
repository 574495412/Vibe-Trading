"""Source-clock and reported-share proxy preparation for native industry factors.

These are conditional research inputs. Neither a dated SEC header nor a
reported-share proxy certifies contemporaneous CRSP industry or market equity.
No current-company SIC, missing snapshot or delayed share fact is backfilled.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
from typing import Mapping

import numpy as np
import pandas as pd


def _clock(value):
    stamp=pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError('Timezone-aware source and decision clocks required')
    return stamp.tz_convert('UTC')


def _positive(value):
    if isinstance(value,bool):return None
    try:
        number=Decimal(str(value))
    except (InvalidOperation,ValueError):return None
    return number if number.is_finite() and number>0 else None


def _cap(row, *, symbol, now, source_date):
    if not row:return None,'missing_same_month_snapshot'
    if row.get('lifecycle_exclusion'):return None,'known_lifecycle_exclusion'
    if row.get('market_proxy_unknown_reason'):return None,row['market_proxy_unknown_reason']
    if row.get('symbols')!=[symbol]:return None,'unknown_or_multiple_share_classes'
    snapshot=_clock(row.get('asof'))
    if snapshot>now:return None,'snapshot_not_yet_available'
    if (snapshot.year,snapshot.month)!=(now.year,now.month):return None,'not_same_month_snapshot'
    if source_date!=now.date():return None,'not_decision_session_snapshot'
    if snapshot.date()!=source_date:raise ValueError('Snapshot key and actual observation clock disagree')
    shares,rolled=row.get('reported_shares',{}),row.get('rolled_shares',{})
    if shares.get('status')!='AVAILABLE_REPORTED_SHARES' or rolled.get('status')!='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES':
        return None,'unknown_reported_or_rolled_shares'
    if _clock(shares.get('available_at'))>snapshot:return None,'shares_not_yet_available'
    observed=pd.Timestamp(shares.get('observation_date'))
    if pd.isna(observed):return None,'missing_share_observation_date'
    if observed.tzinfo is not None:raise ValueError('Share observation date must be a date')
    age=(now.date()-observed.date()).days
    if not 0<=age<=183:return None,'stale_or_future_share_observation'
    if shares.get('unit')!='shares':return None,'wrong_share_unit'
    raw,rolled_n,quote,cap=(_positive(x) for x in [shares.get('value'),rolled.get('value'),row.get('nominal_quote'),row.get('market_value_proxy')])
    if any(x is None for x in [raw,rolled_n,quote,cap]):return None,'invalid_proxy_components'
    if cap!=quote*rolled_n:raise ValueError('Market-equity proxy disagrees with its supplied nominal price and rolled shares')
    if not np.isfinite(float(cap)) or float(cap)<=0:return None,'proxy_float_overflow_or_underflow'
    return float(cap),None


def admit_reported_market_proxy(row,*,symbol,asof,source_date,nominal_quote):
    """Public strict consumer of an existing source-backed share snapshot.

    Reuses native clock/class/lifecycle/proxy rules,additionally checks exact
    quoted-price binding,original share-fact rows,and integer split arithmetic.
    This remains a reported-share proxy,not exact contemporaneous company MVE.
    """
    now=_clock(asof);day=pd.Timestamp(source_date).date()
    value,reason=_cap(row,symbol=symbol,now=now,source_date=day)
    out=dict(status='UNKNOWN',reason=reason,value=None,exact_current_market_equity_certified=False)
    if value is None:return out
    quoted=_positive(nominal_quote)
    if quoted is None or quoted!=_positive(row['nominal_quote']):out['reason']='nominal_quote_binding_mismatch';return out
    shares=row['reported_shares'];rolled=row['rolled_shares'];raw=_positive(shares['value'])
    if raw!=int(raw) or shares.get('tag')!='dei:EntityCommonStockSharesOutstanding':out['reason']='invalid_reported_share_identity';return out
    if (not shares.get('report_date') or not shares.get('filed_date')
            or not shares['report_date']<=shares['observation_date']<=shares['filed_date']
            or shares.get('form') not in {'10-K','10-K/A','10-Q','10-Q/A','20-F','20-F/A','40-F','40-F/A'}):
        out['reason']='invalid_share_report_period';return out
    facts=shares.get('source_rows',[])
    if not facts or any(r.get('accn')!=shares.get('accession') or r.get('form')!=shares.get('form')
            or r.get('start') is not None or r.get('end')!=shares.get('observation_date')
            or _positive(r.get('val'))!=raw or r.get('filed')!=shares['filed_date'] or pd.Timestamp(r['filed']).date()>now.date()
            for r in facts):
        out['reason']='unverified_reported_share_rows';return out
    quantity=raw;previous=shares['observation_date']
    for event in rolled.get('events',[]):
        session=event.get('session');ratio=_positive(event.get('ratio'))
        if (event.get('symbol')!=symbol or event.get('kind')!='INTEGER_FORWARD_SPLIT_MODEL'
                or not isinstance(session,str) or not previous<session<=str(day)
                or ratio is None or ratio<2 or ratio!=int(ratio)):
            out['reason']='unsupported_or_unordered_share_unit_event';return out
        quantity*=ratio;previous=session
    if quantity!=_positive(rolled.get('value')):out['reason']='rolled_share_quantity_mismatch';return out
    out.update(status='KNOWN_REPORTED_MARKET_PROXY',reason='existing_reported_share_proxy_not_exact_MVE',
               value=row['market_value_proxy'],asof=now.isoformat(),share_observation_date=shares['observation_date'])
    return out


def prepare_industry_peer_inputs(monthly_close: pd.DataFrame, monthly_return: pd.DataFrame, *,
                                  decision_clocks: pd.Series, security_members: Mapping,
                                  classifications: Mapping, market_value_snapshots: Mapping):
    """As-of monthly native factor panels plus all unknown/known input states.

    ``security_members`` explicitly maps the price label to an anchored original
    symbol and CIK. Classification rows come from exact original header parsing.
    A snapshot must exist in this calendar month and be known by its actual
    trading-session close clock; no preceding month's proxy is carried forward.
    """
    if (not isinstance(monthly_close.index,pd.DatetimeIndex) or not monthly_close.index.is_unique
            or not monthly_close.index.is_monotonic_increasing or not monthly_close.columns.is_unique):
        raise ValueError('Unique ascending monthly input grid required')
    if not monthly_return.index.equals(monthly_close.index) or not monthly_return.columns.equals(monthly_close.columns):
        raise ValueError('Aligned return and close panels required')
    if not decision_clocks.index.equals(monthly_close.index):raise ValueError('Aligned decision clocks required')
    periods=monthly_close.index.tz_localize(None).to_period('M')
    if not periods.is_unique or (len(periods)>1 and not np.all(np.diff(periods.asi8)==1)):
        raise ValueError('Consecutive calendar months required')
    clocks=[_clock(c) for c in decision_clocks]
    if any((c.year,c.month)!=(p.year,p.month) for c,p in zip(clocks,periods,strict=True)):
        raise ValueError('Decision must be in its labeled month')
    snapshots={}
    for date,rows in market_value_snapshots.items():
        period=pd.Timestamp(date).to_period('M')
        if period in snapshots:raise ValueError('Ambiguous multiple source snapshots in one month')
        snapshots[period]=(pd.Timestamp(date).date(),rows)
    weights=pd.DataFrame(np.nan,index=monthly_close.index,columns=monthly_close.columns)
    codes=weights.copy();audit=[]
    for label in monthly_close.columns:
        member=security_members.get(label)
        if not member:
            audit.append(dict(symbol=label,status='unknown_price_label_identity'));continue
        cik=member.get('cik');original=member.get('historical_symbol')
        if not re.fullmatch(r'\d{10}',str(cik)) or not isinstance(original,str):
            raise ValueError('Explicit anchored CIK and original symbol required')
        header=classifications.get(cik)
        for date,period,now in zip(monthly_close.index,periods,clocks,strict=True):
            row=dict(symbol=label,month=str(period),asof=now.isoformat(),cik=cik)
            if header and header.get('sic'):
                if header['cik']!=cik or not re.fullmatch(r'\d{4}',header['sic']):raise ValueError('Original header identity/SIC mismatch')
                if _clock(header['available_at'])<=now:
                    code=int(header['sic'][:2])
                    if 1<=code<=99 and header['sic'] not in {'8880','9995','9999'}:codes.loc[date,label]=code
            source_date,source_rows=snapshots.get(period,(now.date(),{}))
            cap,reason=_cap(source_rows.get(cik),symbol=original,now=now,source_date=source_date)
            if cap is not None:weights.loc[date,label]=cap
            row.update(industry_code=None if pd.isna(codes.loc[date,label]) else int(codes.loc[date,label]),
                       market_value_proxy=cap,proxy_unknown_reason=reason,
                       classification_unknown=bool(pd.isna(codes.loc[date,label])))
            audit.append(row)
    returns=monthly_return.astype(float).where(lambda x:np.isfinite(x)&x.ge(-1))
    close=monthly_close.astype(float).where(lambda x:np.isfinite(x)&x.gt(0))
    return dict(close=close,monthly_total_return=returns,industry_code=codes,market_value_proxy=weights),audit
