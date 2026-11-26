"""Independent source/window/decimal arithmetic audit without native selectors."""
from bisect import bisect_left
from decimal import Decimal
from io import StringIO
from pathlib import Path
import csv
import re
import zipfile

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import exchange_calendars as xcals

from common import HERE, read, save, sha, panel


def main():
    p=read(HERE/'protocol.json');out=HERE/'runtime';paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    dependencies=read(out/'source_dependencies.json')
    for path,digest in dependencies.items():assert sha(path)==digest,path
    records=read(out/'issuer_records.json');raw_events={s:{}for s in records}
    by_cik={r['issuer_cik']:s for s,r in records.items()}
    fields=['form','items','accessionNumber','acceptanceDateTime','reportDate','filingDate']
    for path in dependencies:
        source=Path(path)
        if source.name.endswith('.receipt.json'):continue
        symbol=by_cik[source.parent.name];doc=read(source)
        data=doc['filings']['recent']if 'filings'in doc else doc
        for i,form in enumerate(data['form']):
            row={k:data[k][i]for k in fields}
            if (form!='8-K'or'2.02'not in[x.strip()for x in(row['items']or'').split(',')]
                or not '2020-01-01'<=row['filingDate']<='2026-09-30'):continue
            acc=row['accessionNumber']
            if acc in raw_events[symbol]:assert raw_events[symbol][acc]==row
            raw_events[symbol][acc]=row
    record_count=0
    for symbol,item in records.items():
        expected=raw_events[symbol];assert len(expected)==len(item['rows'])
        for row in item['rows']:
            assert {k:row[k]for k in fields}==expected[row['accessionNumber']]
            record_count+=1
    close=panel(out/'source_close.csv');raw=panel(out/'raw.csv');base=panel(paths['baseline'])
    table=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in close.columns])).to_pandas()
    table['date']=pd.to_datetime(table.date)
    expected_close=table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close')
    expected_close=expected_close.rename(columns=lambda s:s+'.US').reindex(index=close.index,columns=close.columns).rename_axis(columns=None).astype(float)
    pd.testing.assert_frame_equal(close,expected_close,check_exact=True,check_names=False)
    with zipfile.ZipFile(paths['daily_french'])as archive:
        lines=archive.read('F-F_Research_Data_Factors_daily.csv').decode('utf-8-sig').splitlines()
    ff={}
    for line in lines:
        row=next(csv.reader([line]))
        if row and re.fullmatch(r'\d{8}',row[0].strip()):
            day=pd.to_datetime(row[0].strip(),format='%Y%m%d').strftime('%Y-%m-%d')
            ff[day]=(Decimal(row[1].strip())+Decimal(row[4].strip()))/100
    market=panel(out/'source_market.csv').iloc[:,0]
    for day,value in market.items():assert abs(value-float(ff[str(day.date())]))<1e-16
    calendar=xcals.get_calendar('XNYS',start='2019-12-01',end='2026-10-31')
    price_days=list(close.index);windows={}
    for symbol,item in records.items():
        candidates=[]
        for row in raw_events[symbol].values():
            acceptance=pd.Timestamp(row['acceptanceDateTime']).tz_convert('UTC')
            date=acceptance.tz_convert('America/New_York').tz_localize(None).normalize()
            anchor=bisect_left(price_days,date)
            if anchor<3 or anchor+1>=len(price_days):continue
            candidates.append(dict(accession=row['accessionNumber'],known=acceptance+pd.Timedelta(hours=1),
                end=calendar.session_close(price_days[anchor+1]),prices=price_days[anchor-3:anchor+2],
                returns=price_days[anchor-2:anchor+2]))
        windows[symbol]=candidates
    source_units=read(paths['unit_events']);units={}
    for row in source_units['pure_splits']+source_units['nonordinary']:
        units.setdefault(row['symbol'],[]).append(pd.Timestamp(row['date']))
    input_panels={k:panel(out/(k+'.csv'))for k in ['announcement_stock_return_sum','announcement_market_return_sum']}
    proofs=read(out/'snapshots.json');assert len(proofs)==20790
    cells=0;known=0;max_error=0.;clock_comparisons=0
    original=read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json')
    for proof in proofs:
        day=pd.Timestamp(proof['decision']);symbol=proof['symbol'];cutoff=calendar.session_close(day)
        assert pd.Timestamp(proof['decision_at'])==cutoff
        if symbol==close.columns[0]:
            assert pd.Timestamp(original[proof['decision']]['asof'])-cutoff==pd.Timedelta(minutes=5)
            # SEC known/end clocks have second precision; no relevant input in
            # this actual gap for the independently enumerated source events.
            for items in windows.values():
                assert not any(cutoff<e['known']<=cutoff+pd.Timedelta(minutes=5)
                    and e['end']<=cutoff+pd.Timedelta(minutes=5) for e in items)
            clock_comparisons+=1
        possible=[e for e in windows[symbol]if e['known']<=cutoff and e['end']<=cutoff
            and 0<=day.to_period('M').ordinal-e['end'].tz_convert('America/New_York').tz_localize(None).to_period('M').ordinal<=6]
        expected=None;reason='no_completed_event_within_six_calendar_month_lags'
        if possible:
            event=max(possible,key=lambda e:(e['end'],e['known'],e['accession']))
            assert proof['accession']==event['accession']
            assert proof['source_price_dates']==[str(x.date())for x in event['prices']]
            assert proof['source_return_dates']==[str(x.date())for x in event['returns']]
            values=close.loc[event['prices'],symbol]
            if any(event['prices'][0]<=d<=event['prices'][-1]for d in units.get(symbol,[])):
                reason='crossed_known_unit_event'
            elif not np.isfinite(values).all()or not values.gt(0).all():reason='missing_or_invalid_event_price'
            else:
                nums=[Decimal(str(v))for v in values]
                stock=sum((b/a-1 for a,b in zip(nums[:-1],nums[1:])),Decimal(0))
                benchmark=sum((ff[str(d.date())]for d in event['returns']),Decimal(0))
                expected=stock-benchmark;reason=None;known+=1
                assert abs(input_panels['announcement_stock_return_sum'].at[day,symbol]-float(stock))<1e-12
                assert abs(input_panels['announcement_market_return_sum'].at[day,symbol]-float(benchmark))<1e-12
        assert proof['reason']==reason and(proof['status']=='known')==(expected is not None)
        admitted=expected is not None and pd.notna(base.at[day,symbol])
        assert pd.notna(raw.at[day,symbol])==admitted
        if admitted:
            error=abs(raw.at[day,symbol]-float(expected));assert error<1e-12;max_error=max(max_error,error)
        cells+=1
    save(HERE/'independent_input_verification.json',dict(raw_metadata_records_checked=record_count,
        original_price_cells_checked=int(close.size),French_market_rows_checked=len(market),
        stock_decisions_checked=cells,known_snapshot_cells=known,maximum_decimal_factor_error=max_error,
        actual_close_original_plus5minute_information_sets_checked=clock_comparisons,
        native_announcement_functions_called=0,new_account_returns_computed=0,goal_complete=False))
    print('INDEPENDENT_INPUTS',record_count,'SEC records;',cells,'snapshots;maxfactorerror',max_error)


if __name__=='__main__':main()
