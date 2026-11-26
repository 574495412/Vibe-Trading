"""Prepare native quarterly inputs from already captured SEC sources only."""
from collections import Counter
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from common import HERE,read,save,sha
from research.reported_shares_inputs_20261105_v1.build import filings
from backtest.loaders.sec_quarterly_revenue import quarterly_revenue_records,select_revenue_snapshot


def main():
    protocol=read(HERE/'protocol.json')
    for p,h in protocol['inputs'].items():assert sha(p)==h,p
    out=HERE/'runtime/snapshots';out.mkdir(exist_ok=False)
    members=read(HERE.parent/'sue_native_20261106_v1/protocol.json')['issuer_members']
    calendar=xcals.get_calendar('XNYS',start='2020-01-01',end='2027-01-01')
    schedule=calendar.schedule.loc['2020-01-01':'2026-09-30'];ends=schedule.groupby(schedule.index.to_period('M')).tail(1);dates=ends.index
    codes=list(pd.read_csv(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',nrows=0).columns[1:])
    values=pd.DataFrame(np.nan,index=dates,columns=codes);allowed=pd.DataFrame(False,index=dates,columns=codes)
    unit_events=read(HERE.parent/'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published']
    sources={};counts=Counter();clocks=0;quarter_records_count=0
    for number,(cik,symbols) in enumerate(sorted(members.items()),1):
        folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        metadata=filings(folder,sources);path=folder/'companyfacts.json';receipt=read(path.with_name(path.name+'.receipt.json'))
        assert receipt['status']=='CAPTURED' and sha(path)==receipt['sha256'];sources[str(path)]=receipt['sha256']
        records=quarterly_revenue_records(metadata,read(path).get('facts',{}).get('us-gaap',{}));quarter_records_count+=len(records)
        snapshots={str(day.date()):select_revenue_snapshot(records,ends.at[day,'close']) for day in dates}
        subset=[s+'.US' for s in symbols if s+'.US' in codes]
        reason='not_single_historical_class' if len(symbols)!=1 or len(subset)!=1 else None
        for day in dates:counts[snapshots[str(day.date())]['status']]+=1
        if reason:counts[reason]+=1
        else:
            symbol=subset[0]
            for i,day in enumerate(dates):
                state=snapshots[str(day.date())]
                if state['value'] is None:continue
                assert pd.Timestamp(state['available_at'])<=ends.at[day,'close']
                assert 75<=(pd.Timestamp(state['period_end'])-pd.Timestamp(state['start'])).days+1<=105
                values.at[day,symbol]=float(state['value']);clocks+=1
                history=[snapshots[str(dates[j].date())] for j in range(max(i-60,i%3),i+1,3) if snapshots[str(dates[j].date())]['value'] is not None]
                earliest=min(r['start'] for r in history);blocked=any(earliest<=e['date']<=str(day.date()) for e in unit_events.get(symbol[:-3],[]))
                allowed.at[day,symbol]=not blocked;counts['unit_blocked_snapshot_states']+=bool(blocked)
        save(out/'issuers'/(cik+'.json'),dict(cik=cik,symbols=symbols,security_admission_reason=reason,records=records,snapshots=snapshots))
        if number%100==0:print('REVENUE_SNAPSHOT_ISSUERS',number,flush=True)
    values.to_csv(out/'revenue_per_share.csv');allowed.to_csv(out/'unit_admission.csv');save(out/'decision_clocks.json',{str(d.date()):ends.at[d,'close'].isoformat() for d in dates})
    save(HERE/'snapshot_receipt.json',dict(issuer_count=len(members),months=len(dates),source_quarter_records=quarter_records_count,known_snapshot_clock_checks=clocks,counts=dict(counts),sources=sources,files={str(p):sha(p) for p in out.rglob('*') if p.is_file()},native_owner='backtest.loaders.sec_quarterly_revenue',new_SEC_requests=0,new_corporate_action_requests=0,factor_values_computed=False,account_returns_computed=False,source_api_vintage_certified=False))
    print('REVENUE_SNAPSHOT_COMPLETE',quarter_records_count,clocks,dict(counts),flush=True)


if __name__=='__main__':main()
