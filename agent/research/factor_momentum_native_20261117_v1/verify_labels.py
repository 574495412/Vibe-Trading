"""Independent raw nominal endpoint, complete-window and action-mask audit."""
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import exchange_calendars as xcals
from common import HERE,read,save,panel


def main():
    p=read(HERE/'protocol.json');out=HERE/'runtime'
    actual=panel(out/'component_labels.csv');old=panel(p['inputs']['old_label_mask68']['path'])
    dates=panel(p['inputs']['volume']['path']).index;dates=dates[dates<=pd.Timestamp('2026-09-30')]
    table=ds.dataset(p['inputs']['nominal']['path']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in actual.columns])).to_pandas()
    table['date']=pd.to_datetime(table.date)
    prices=table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(columns=lambda s:s+'.US').reindex(index=dates,columns=actual.columns).astype(float)
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2026-09-30')
    events=[]
    for event in read(p['inputs']['base_config']['path'])['us_corporate_actions']:
        if event['kind']in {'dividend','cash_dividend'}or event['symbol']not in prices.columns:continue
        date=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
        if dates[0]<=date<=dates[-1]:events.append((dates[dates.searchsorted(date)],event['symbol']))
    native_windows=read(out/'label_windows.json');known=unknown=0;error=0.
    for i,start in enumerate(actual.index):
        month=start.to_period('M')+1
        end=cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1]
        assert str(end.date())==native_windows[i]['end']
        sessions=cal.sessions_in_range(start,end);assert len(sessions)-1==native_windows[i]['sessions']
        window=prices.loc[sessions];bad={symbol for date,symbol in events if start<date<=end}
        for symbol in actual.columns:
            values=window[symbol].to_numpy();valid=bool(np.isfinite(values).all()and(values>0).all()and symbol not in bad and pd.notna(old.at[start,symbol]))
            value=actual.at[start,symbol];assert pd.notna(value)==valid
            if valid:
                expected=float(values[-1]/values[0]-1);difference=abs(value-expected)
                assert difference<1e-12;error=max(error,difference);known+=1
            else:unknown+=1
    assert known==33122 and known+unknown==68*495
    save(HERE/'independent_label_verification.json',dict(formation_months=68,stock_label_cells=68*495,
        known_price_only_labels=known,unknown_price_only_labels=unknown,maximum_endpoint_return_error=error,
        nominal_daily_price_cells_read=prices.size,complete_holding_windows_checked=True,
        noncash_action_crossings_excluded=True,cash_dividends_added=False,
        latest_price_session=str(dates[-1].date()),native_label_function_called=False,goal_complete=False))
    print('INDEPENDENT_LABELS',known,unknown,error,flush=True)


if __name__=='__main__':main()
