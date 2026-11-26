"""Independent ordinal score timing on actual native-loaded quote calendars."""
import math
import pandas as pd


def aligned_selector_scores(data, decisions, field, artifacts):
    # The CSV producer's date labels are not automatically execution bars.
    # Actual loaded calendars retain the LocalLoader's OHLC validity filters.
    calendars = {}
    for symbol in sorted(data):
        path = artifacts/('ohlcv_'+symbol+'.csv')
        if path.exists():
            dates = pd.DatetimeIndex(pd.to_datetime(pd.read_csv(path,usecols=['trade_date']).trade_date))
            if len(dates):calendars[symbol]=dates
    master = pd.DatetimeIndex(sorted(set().union(*(set(dates) for dates in calendars.values()))))
    master_positions = {day:i for i,day in enumerate(master)}
    signals = {}
    for label in decisions.values():
        day = pd.Timestamp(label)
        values = {s:float(data[s].at[day,field]) for s,dates in calendars.items()
                  if day in dates and data[s].at[day,'decision_monthly']==1
                  and pd.notna(data[s].at[day,field])}
        ordered = sorted(values,key=lambda s:(-values[s],s))
        signals[day] = {s:(len(calendars)-i)/len(calendars) for i,s in enumerate(ordered)}
    result = {}
    missing_current_decision = []
    for execution,label in decisions.items():
        day = pd.Timestamp(execution);values = {}
        for symbol,dates in calendars.items():
            index = dates.searchsorted(day,side='right')-1
            if index < 1:continue
            last = dates[index]
            if master_positions[day]-master_positions[last]>5:continue
            previous = dates[index-1]
            strength = signals.get(previous,{}).get(symbol,0.)
            if strength>0 and math.isfinite(strength):values[symbol]=strength
            if pd.Timestamp(label) in dates and day not in dates:
                missing_current_decision.append(dict(symbol=symbol,decision=label,execution=execution,
                    last_native_bar=str(last.date()),shifted_signal_source=str(previous.date()),lagged_strength=strength))
        result[execution] = values
    return result,missing_current_decision
