"""Causal native feature moments of completed,priced event windows;no account."""
import math
import numpy as np
import pandas as pd


def completed_response_moments(responses,windows,decision_closes,*,lookback_days=365):
    if (not isinstance(responses,pd.DataFrame) or not responses.index.is_unique
            or not responses.index.is_monotonic_increasing or not responses.columns.is_unique
            or type(lookback_days) is not int or lookback_days<1):raise ValueError('Unique response axes and fixed history required')
    days=decision_closes.index
    if not days.is_unique or not days.is_monotonic_increasing:raise ValueError('Unique ordered decisions required')
    for clock in decision_closes:
        if pd.isna(clock) or pd.Timestamp(clock).tzinfo is None:raise ValueError('Explicit decision close clocks required')
    ends=set();admitted=[]
    for window in windows:
        available,completion=pd.Timestamp(window['available_at']),pd.Timestamp(window['completion_at'])
        day=pd.Timestamp(window['sessions'][-1]);weight=window['novelty']
        if (available.tzinfo is None or completion.tzinfo is None or completion<available
                or day not in responses.index or day in ends or not math.isfinite(weight) or not 0<=weight<=1):raise ValueError('Known unique completed window with bounded novelty required')
        ends.add(day);admitted.append((day,available,completion,float(weight)))
    shape=(len(days),len(responses.columns));arrays={k:np.zeros(shape) for k in ['weighted_sum','weight_sum','unweighted_sum','complete_windows']};records=[]
    for i,(day,cutoff) in enumerate(decision_closes.items()):
        eligible=[w for w in admitted if cutoff-pd.Timedelta(days=lookback_days)<=w[1]<=w[2]<=cutoff]
        for end,available,completion,weight in eligible:
            values=responses.loc[end].to_numpy(dtype=float);known=np.isfinite(values)
            arrays['weighted_sum'][i]+=np.where(known,values*weight,0.)
            arrays['weight_sum'][i]+=np.where(known,weight,0.)
            arrays['unweighted_sum'][i]+=np.where(known,values,0.)
            arrays['complete_windows'][i]+=known
        records.append(dict(decision=str(day.date()),event_windows=len(eligible),event_ends=[str(w[0].date()) for w in eligible]))
    return dict(panel={k:pd.DataFrame(v,index=days,columns=responses.columns) for k,v in arrays.items()},history=records)
