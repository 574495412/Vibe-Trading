"""Native source-bound spot/three-month Cboe term state at actual equity opens."""
from urllib.parse import urlsplit
import pandas as pd
from backtest.loaders.cboe_vix import _calendar,cboe_vix_session_inputs,vix_inputs_at_open

def vix_term_structure_at_open(spot,three_month,execution_sessions):
    """Use exact preceding XNYS observations, never current/unavailable values.

    Sources require index_id/body/source_url/source_sha256. The existing
    native parser owns OHLC validation and modeled17:15NY availability.
    Missing/invalid yesterday stays UNKNOWN, not a default bearish state.
    """
    calendar=_calendar(execution_sessions);prepared=[];audits={}
    for source,name in [(spot,'VIX'),(three_month,'VIX3M')]:
        if not isinstance(source,dict)or not {'index_id','body','source_url','source_sha256'}<=set(source):raise ValueError('Explicit source bytes,identity,URL and SHA required')
        url=urlsplit(source['source_url'])
        if (source['index_id']!=name or url.scheme!='https'or url.netloc not in {'cdn.cboe.com','cdn-api.cboe.com'}
            or url.path!=f'/api/global/us_indices/daily_prices/{name}_History.csv'or url.query or url.fragment):
            raise ValueError('Exact official Cboe index identity and daily-file URL required')
        sessions=calendar.sessions_in_range(calendar.previous_session(execution_sessions[0]),execution_sessions[-1])
        parsed=cboe_vix_session_inputs(source['body'],sessions,source_sha256=source['source_sha256'])
        prepared.append(vix_inputs_at_open(parsed['data'],execution_sessions));audits[name]=parsed['audit']
    if spot['source_sha256']==three_month['source_sha256']:raise ValueError('Distinct spot and three-month source bytes required')
    short,long=prepared;known=short.observation_known&long.observation_known
    result=pd.DataFrame(index=execution_sessions)
    result['source_session']=short.source_session
    if not short.source_session.equals(long.source_session):raise ValueError('Identical preceding source sessions required')
    result['execution_at']=short.execution_at;result['available_at']=short.available_at
    result['spot_close']=short.vix_close;result['three_month_close']=long.vix_close
    result['ratio']=(long.vix_close/short.vix_close).where(known)
    result['known']=known;result['risk_on']=pd.Series(pd.NA,index=execution_sessions,dtype='boolean')
    result.loc[known,'risk_on']=result.loc[known,'ratio'].gt(1.)
    result['reason']=['known'if k else f'spot:{a};three_month:{b}'for k,a,b in zip(known,short.reason,long.reason)]
    result.attrs.update(source_hashes={'VIX':spot['source_sha256'],'VIX3M':three_month['source_sha256']},historical_firstseen_certified=False)
    return dict(data=result,source_audits=audits)
