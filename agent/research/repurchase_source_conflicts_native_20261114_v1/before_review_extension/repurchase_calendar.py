"""Sparse reviewed intention notifications on completed venue-close clocks.

Local input extension, not complete news coverage or certified executions.
"""
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.historical_events import _utc
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at


def repurchase_notice_calendar(documents, relations, terms, bodies, sources,
                               decisions, *, counterfactual_review_clock=False):
    """Validate original filings natively;retain uncertainty as a separate feed.

    A source-disclosure ID is not an independently certified program episode.
    Exactly one original version per event is required;this adapter cannot
    silently turn a later revision into an earlier notification.
    """
    if (not isinstance(decisions, pd.DatetimeIndex) or decisions.empty
            or decisions.tz is not None or not decisions.equals(decisions.normalize())
            or not decisions.is_unique or not decisions.is_monotonic_increasing):
        raise ValueError('Ordered unique local session labels required')
    if documents.event_id.duplicated().any():
        raise ValueError('One original document version per event required')
    if not isinstance(counterfactual_review_clock, bool):
        raise ValueError('Explicit boolean counterfactual review clock required')
    cal=xcals.get_calendar('XNYS',start=decisions[0]-pd.Timedelta(days=7),end=decisions[-1]+pd.Timedelta(days=7))
    if not decisions.isin(cal.sessions).all():raise ValueError('Actual XNYS sessions required')
    closes=pd.DatetimeIndex([cal.session_close(d)for d in decisions])
    r=relations.copy();t=terms.copy();available=dict(zip(documents.event_id,documents.available_at))
    if counterfactual_review_clock:
        r['known_at']=r.event_id.map(available);links=dict(zip(r.link_id,r.event_id))
        t['terms_known_at']=t.link_id.map(lambda k:available[links[k]])
    rows=[]
    for symbol in documents.symbol.unique():
        d=documents[documents.symbol.eq(symbol)];rr=r[r.event_id.isin(set(d.event_id))];tt=t[t.link_id.isin(set(rr.link_id))]
        table=issuer_repurchase_news_at(d,rr,tt,bodies,symbol=symbol,as_of=closes[-1],lookback_days=2200)
        rows.extend(table.to_dict('records'))
    # Select rows at their own source availability. Actual future annotations
    # remain future even if a later audit knows their content.
    admitted={};positive=[];seen=set()
    for row in rows:
        if (not row['repurchase_terms_known'] or pd.isna(row['terms_available_at'])
                or pd.Timestamp(row['terms_available_at'])>pd.Timestamp(row['available_at'])):continue
        key=(row['event_id'],row['symbol']);admitted[key]=row
        if row['authorization_state']!='current_authorization_disclosure' or row['program_change']=='extension':continue
        identity=(row['content_sha256'],row['symbol'])
        if identity in seen:continue
        seen.add(identity);positive.append(dict(notification_id=row['link_id'],event_id=row['event_id'],symbol=row['symbol'],content_sha256=row['content_sha256'],available_at=pd.Timestamp(row['available_at']).isoformat(),program_change=row['program_change']))
    def session_of(value):
        stamp=_utc([value],'source availability')[0]
        if stamp<closes[0]-pd.Timedelta(days=7):raise ValueError('Decision calendar must span original source history')
        pos=int(closes.searchsorted(stamp,side='left'))
        return None if pos==len(closes)else str(decisions[pos].date())
    notices={};uncertainty={};unplaced=[];source_ids=set()
    for row in positive:
        day=session_of(row['available_at'])
        if day is not None:notices.setdefault(day,[]).append(row)
    for source in sources:
        sid=source['source_id']
        if sid in source_ids:raise ValueError('Unique original source IDs required')
        source_ids.add(sid)
        if source['status']not in {'primary_source_ready_for_semantic_review','unknown'}:raise ValueError('Explicit closed source status required')
        symbols=source['symbols']
        if not isinstance(symbols,list)or not symbols or not all(isinstance(s,str)and s for s in symbols):raise ValueError('Explicit issuer symbols required')
        try:
            pub=_utc([source['published_at']],'publication')[0];at=_utc([source['available_at']],'availability')[0]
        except (ValueError,TypeError):
            unplaced.append(dict(source_id=sid,symbols=list(symbols),published_at=source['published_at'],available_at=source['available_at'],reported_filing_date=source.get('filing_date'),reason='source_clock_unavailable'))
            continue
        if at<pub:raise ValueError('Source availability cannot precede publication')
        day=session_of(at)
        if day is None:continue
        for symbol in symbols:
            eid=sid+'__'+symbol;known=admitted.get((eid,symbol))
            if known is not None and known['authorization_state']!='unresolved':continue
            uncertainty.setdefault(day,[]).append(dict(symbol=symbol,source_id=sid,reason='unknown_capture'if source['status']=='unknown'else'unreviewed_or_unresolved_source'))
    for values in notices.values():values.sort(key=lambda x:(x['available_at'],x['symbol'],x['notification_id']))
    return dict(decision_closes={str(d.date()):c.isoformat()for d,c in zip(decisions,closes)},notices=notices,uncertainty=uncertainty,unplaced_uncertainty=unplaced,
        counterfactual_review_clock=counterfactual_review_clock,complete_news_coverage=False,actual_transactions_certified=False,
        identity_scope='exact original source disclosure,not certified independent economic episode',native_projection_symbols=int(documents.symbol.nunique()))
