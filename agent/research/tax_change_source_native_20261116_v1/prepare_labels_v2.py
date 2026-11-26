"""Native calendar prediction labels,never factor inputs or funded returns."""
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from common import HERE,read,save,sha,panel
from backtest.loaders.next_month_price_labels import calendar_month_price_returns


def main():
    p=read(HERE/'protocol.json');base=panel(p['inputs']['baseline']);dates=base.index;codes=base.columns
    old=panel(p['inputs']['labels1m'])
    assert sha(p['inputs']['labels1m'])=='f6c0b2772de09c4984ce0aa4e499a7e8832f344f04b9fb08924cd8886510a597'
    volume=panel(p['inputs']['volume'])
    table=ds.dataset(p['inputs']['nominal']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas()
    table['date']=pd.to_datetime(table.date)
    close=table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(columns=lambda s:s+'.US').reindex(index=volume.index,columns=codes).rename_axis(columns=None).astype(float)
    # Enforce original account/study boundary,not the later raw cache maximum.
    close=close.loc[:pd.Timestamp('2026-09-30')]
    mask=pd.DataFrame(False,index=close.index,columns=codes)
    for event in read(p['inputs']['base_config'])['us_corporate_actions']:
        if event['kind']in{'dividend','cash_dividend'}or event['symbol']not in codes:continue
        day=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
        if close.index[0]<=day<=close.index[-1]:mask.at[close.index[close.index.searchsorted(day)],event['symbol']]=True
    one=calendar_month_price_returns(close,dates,event_mask=mask,horizon_months=1)
    one_labels=one['returns'].where(old.notna())
    pd.testing.assert_frame_equal(one_labels,old,check_exact=True,check_names=False)
    primary=calendar_month_price_returns(close,dates,event_mask=mask,horizon_months=3)
    labels=primary['returns'].copy();month=old.copy();month.index=old.index.to_period('M')
    mature=[]
    for window in primary['windows']:
        decision=pd.Timestamp(window['decision'])
        if not window['mature']:
            assert labels.loc[decision].isna().all();continue
        period=decision.to_period('M')
        admitted=month.reindex(pd.period_range(period,period+2,freq='M')).notna().all()
        labels.loc[decision]=labels.loc[decision].where(admitted)
        mature.append(window['decision'])
    assert len(mature)==40 and mature[-1]=='2026-06-30'
    out=HERE/'runtime/labels';out.mkdir(exist_ok=False)
    old.to_csv(out/'labels1m.csv');labels.to_csv(out/'labels3m.csv')
    save(out/'windows3m.json',primary['windows'])
    save(out/'label_verification.json',dict(primary_horizon='3actualcalendar-monthends',mature_decisions=mature,
        full42decision_feature_window_preserved=True,one_month_native_labels_exact_to_corrected_frozen_input=True,
        one_month_finite_labels=int(old.notna().sum().sum()),three_month_finite_labels=int(labels.notna().sum().sum()),
        three_month_mask_requires_all3prior_corrected1mlegs=True,known_noncashdividend_event_crossings_censored=True,
        return_basis='nominal_price_returns_excluding_all_cash_dividends',overlapping_labels_not_account_returns=True,
        latest_nominal_price_date=str(close.index[-1].date()),new_price_or_action_requests=0))
    print('LABELS',int(labels.notna().sum().sum()),'cells;40mature/2unknownmonths',flush=True)


if __name__=='__main__':main()
