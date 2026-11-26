"""Native daily-price response admission for the local USMPD ED4 hypothesis."""
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from backtest.loaders.usmpd import usmpd_observations_at
from src.quantlib.policy_response import fit_policy_response_betas


def policy_response_beta_inputs(close, market, blocked, observations, decision_closes, *,
        lookback_events=40, min_observations=24, max_age_days=63,
        counterfactual_event_clock=False):
    """Last40 source meetings before latest event; latest event never trains beta.

    The one-session stock-minus-SPY log return is an explicit daily proxy for
    relative exposure, not a replicated source intraday response or causal shock
    identification. Completed market windows and source availability are both
    required. Original source rows are selected before checking per-stock data.
    """
    if (not isinstance(close,pd.DataFrame) or not isinstance(market,pd.Series)
            or not close.index.equals(market.index) or not close.index.equals(blocked.index)
            or not close.columns.equals(blocked.columns) or not close.index.is_unique
            or not close.columns.is_unique or close.index.tz is not None
            or not close.index.is_monotonic_increasing or close.empty
            or blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in blocked.dtypes)):
        raise ValueError('Aligned complete daily price axes and known boolean masks required')
    if (type(lookback_events) is not int or type(min_observations) is not int
            or type(max_age_days) is not int or lookback_events<min_observations
            or min_observations<2 or max_age_days<1):
        raise ValueError('Fixed bounded event window/count/age required')
    if (not isinstance(decision_closes,pd.Series) or not decision_closes.index.is_unique
            or not decision_closes.index.is_monotonic_increasing or decision_closes.empty
            or not decision_closes.index.isin(close.index).all()):
        raise ValueError('Unique observed decision sessions required')
    cal=xcals.get_calendar('XNYS',start=close.index[0]-pd.Timedelta(days=7),end=close.index[-1]+pd.Timedelta(days=7))
    if not close.index.equals(cal.sessions_in_range(close.index[0],close.index[-1])):
        raise ValueError('Complete original XNYS session grid required')
    for day,stamp in decision_closes.items():
        if pd.Timestamp(stamp).tzinfo is None or stamp!=cal.session_close(day):
            raise ValueError('Actual exchange decision close required')
    required={'event_kind','instrument','event_id','event_at','modeled_available_at','captured_available_at','value','value_known','unit'}
    if not required<=set(observations):raise ValueError('Native admitted USMPD observations required')
    events=observations[observations.event_kind.eq('Monetary Events')&observations.instrument.eq('ED4')].copy().sort_values('event_at')
    if (events.empty or events.event_id.duplicated().any() or events.event_at.duplicated().any()
            or not events.unit.eq('percentage_points').all()):
        raise ValueError('Unique exact raw ED4 monetary events required')
    events=events.reset_index(drop=True)
    mode='modeled_available_at' if counterfactual_event_clock else 'captured_available_at'
    responses=pd.DataFrame(np.nan,index=events.event_id,columns=close.columns)
    records=[]
    for item in events.itertuples(index=False):
        day=item.event_at.tz_convert('America/New_York').tz_localize(None).normalize()
        where=close.index.get_indexer([day])[0]
        record=dict(event_id=item.event_id,event_at=item.event_at.isoformat(),available_at=getattr(item,mode).isoformat(),
                    session=str(day.date()),previous_session=None,response_complete_at=None,valid_stocks=0,status='unknown_original_event_session_or_price_history')
        if where>0:
            previous=close.index[where-1]
            p=close.iloc[[where-1,where]].to_numpy(dtype=float)
            b=market.iloc[[where-1,where]].to_numpy(dtype=float)
            valid=np.isfinite(p).all(axis=0)&(p>0).all(axis=0)&~blocked.iloc[[where-1,where]].to_numpy().any(axis=0)
            valid &= bool(np.isfinite(b).all() and (b>0).all())
            if np.isfinite(b).all() and (b>0).all():
                with np.errstate(invalid='ignore',divide='ignore'):
                    value=np.log(p[1]/p[0])-np.log(b[1]/b[0])
                responses.loc[item.event_id]=np.where(valid,value,np.nan)
            completion=max(getattr(item,mode),cal.session_close(day))
            record.update(previous_session=str(previous.date()),response_complete_at=completion.isoformat(),
                          valid_stocks=int(valid.sum()),status='completed_daily_proxy')
        records.append(record)
    shape=(len(decision_closes),len(close.columns))
    panels={k:pd.DataFrame(np.nan,index=decision_closes.index,columns=close.columns)for k in ['beta','intercept','n','shock_sumsq','latest_shock']}
    history=[]
    for day,cutoff in decision_closes.items():
        visible=usmpd_observations_at(events,as_of=cutoff,counterfactual_event_clock=counterfactual_event_clock)
        row=dict(decision=str(day.date()),decision_close=cutoff.isoformat(),latest_event_id=None,status='unknown_no_visible_event',training_event_ids=[],joint_stock_min=None,joint_stock_max=None)
        if len(visible):
            latest=visible.sort_values('event_at').iloc[-1]
            pos=events.index[events.event_id.eq(latest.event_id)][0]
            row.update(latest_event_id=latest.event_id,latest_shock=None if not latest.value_known else float(latest.value),latest_available_at=latest.available_at.isoformat())
            age=(cutoff-latest.available_at).total_seconds()/86400
            if age>max_age_days:row['status']='unknown_stale_latest_event'
            elif not latest.value_known or not np.isfinite(latest.value):row['status']='unknown_latest_raw_ED4'
            else:
                candidates=events.iloc[max(0,pos-lookback_events):pos]
                ids=[]
                for k in candidates.index:
                    rec=records[k]
                    if (rec['response_complete_at'] is not None and pd.Timestamp(rec['response_complete_at'])<latest.event_at
                            and getattr(events.iloc[k],mode)<latest.event_at):
                        ids.append(rec['event_id'])
                x=events.set_index('event_id').loc[ids,'value'].where(events.set_index('event_id').loc[ids,'value_known']).to_numpy(dtype=float)
                fit=fit_policy_response_betas(x,responses.loc[ids],min_observations=min_observations)
                for field in ['beta','intercept','n','shock_sumsq']:panels[field].loc[day]=fit[field]
                panels['latest_shock'].loc[day]=float(latest.value)
                row.update(status='known_exposure_inputs'if fit.beta.notna().any()else'unknown_insufficient_joint_history',
                    training_event_ids=ids,fixed_source_window_ids=candidates.event_id.tolist(),
                    joint_stock_min=int(fit.n.min()),joint_stock_max=int(fit.n.max()),fitted_stocks=int(fit.beta.notna().sum()))
        history.append(row)
    return dict(panel=panels,event_responses=responses,event_records=records,history=history,
                counterfactual_event_clock=counterfactual_event_clock,historical_first_seen_certified=False)
