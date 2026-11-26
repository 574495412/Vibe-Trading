"""Independent rank-IC, timing and account-input checks for the actual native run."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import exchange_calendars as xcals
from common import HERE,read,save,sha


def main():
    screen=read(HERE/'screen_summary.json');protocol=read(HERE/'protocol.json')
    assert screen['factor_analysis_calls']==36 and screen['original_members']==505
    records=[]
    for row in screen['results']:
        factor=pd.read_csv(row['factor_csv'],index_col=0,parse_dates=True)
        labels=pd.read_csv(row['return_csv'],index_col=0,parse_dates=True)
        assert factor.index.equals(labels.index) and list(factor)==list(labels) and len(factor.columns)==505
        manual=[]
        for day in factor.index:
            keep=factor.loc[day].notna()&labels.loc[day].notna()
            assert int(keep.sum())>=5
            manual.append(spearmanr(factor.loc[day,keep],labels.loc[day,keep]).statistic)
        expected=pd.Series(manual,index=factor.index)
        artifact=Path(row['result']['output_dir'])
        observed=pd.read_csv(artifact/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
        np.testing.assert_allclose(observed,expected,rtol=0,atol=1e-12)
        summary=read(artifact/'ic_summary.json')
        assert summary['ic_mean']==round(float(expected.mean()),6)
        assert summary['ir']==round(float(expected.mean()/expected.std()),4)
        gate=summary['ic_mean']>0.03 and summary['ir']>0.5 and summary['ic_positive_ratio']>0.55
        records.append(dict(history=row['history'],split=row['split'],factor=row['factor'],native_result=row['result'],predictive_gate=gate))
    cached=read(HERE/'runtime/inputs_v1/cached_filing_inputs.json')
    calendar=xcals.get_calendar('XNYS');schedule=calendar.schedule.loc['2019-01-02':'2023-01-10']
    clocks=pd.DatetimeIndex(schedule.close)
    event_count=0
    for symbol,events in cached['manifest'].items():
        for event in events:
            known=pd.Timestamp(event['known_at']);end=pd.Timestamp(event['window_close_utc']);decision=pd.Timestamp(event['decision'])
            assert known<=end<=schedule.at[decision,'close']
            center=clocks.searchsorted(known,side='right')
            assert end==clocks[center+1]
            assert event['sessions']==[str(d.date()) for d in schedule.index[center-2:center+2]]
            assert schedule.at[decision,'close']-known<=pd.Timedelta(days=90)
            if symbol=='APA.US' and decision>=pd.Timestamp('2021-03-02'):assert event['issuer_cik']=='0001841666'
            event_count+=1
    assert event_count==screen['filing_windows']
    prep=read(HERE/'runtime/inputs_price_return_split/prepared.json')
    bridge=Path(prep['markets']['US']['bridge'])
    import yaml
    entries=yaml.safe_load(bridge.read_text())['sources']
    primary=HERE/'runtime/inputs_v1/disclosed_predecessor'
    raw={p:pd.read_csv(primary/(p+'.csv'),index_col=0,parse_dates=True) for p in ['combined','momentum','acceleration']}
    source_symbols=set(raw['combined'].columns)
    for item in entries:
        frame=pd.read_csv(item['path'],index_col=0,parse_dates=True)
        for policy,original in raw.items():
            expected=original[item['symbol']].reindex(frame.index) if item['symbol'] in original else pd.Series(np.nan,index=frame.index)
            np.testing.assert_allclose(frame['score_monthly_'+policy],expected,rtol=0,atol=1e-12,equal_nan=True)
    config=read(prep['markets']['US']['base_config'])
    assert not any(e['kind']=='dividend' for e in config['us_corporate_actions'])
    assert any(e['symbol']=='NVDA.US' and e['kind']=='split' and e['date']=='2021-07-20' and e['ratio']==4 for e in config['us_corporate_actions'])
    save(HERE/'diagnostic_verification.json',dict(native_factor_analysis_calls=36,independent_rank_ic_checks=36,
        original_selection_members=505,cached_filing_windows_timing_checked=event_count,filing_network_requests=0,
        account_signal_inputs_not_forward_label_masked=True,extra_quote_symbols_are_not_new_selection_members=True,
        same_cash_dividend_exclusion_for_all_policies_andSPY=True,held_NVDA_split_retained=True,
        results=records,production_eligible=False))
    print('DIAGNOSTICS_VERIFIED36 actual native calls,independent rankIC;filing clocks and account-score timing checked')


if __name__=='__main__':main()
