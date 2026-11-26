"""Original BBWI declaration and PXD SEC subsequent-event cash contract."""
from pathlib import Path
import pandas as pd
from common import HERE,BASE,read,save,sha

def main():
    folder=HERE/'runtime/sources_v5';events=[];hashes={}
    r=read(folder/'PXD_10Q_receipt.json');assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256']
    t=' '.join(r['text'].split());i=t.index('On August 2, 2022, the board');clause=t[i:i+390]
    for x in ['$ 1.10','$ 7.47','September 16, 2022','September 6, 2022']:assert x in clause
    index=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw/0001038357/submissions.json';d=read(index);rows=d['filings']['recent'];matches=[n for n,a in enumerate(rows['accessionNumber']) if a=='0001038357-22-000118'];assert len(matches)==1
    n=matches[0];assert rows['primaryDocument'][n]=='pxd-20220630.htm' and rows['form'][n]=='10-Q';accepted=rows['acceptanceDateTime'][n];known=pd.Timestamp(accepted)+pd.Timedelta(hours=1);assert known<pd.Timestamp('2022-09-02 09:30',tz='America/New_York');hashes[str(index)]=sha(index)
    events.append(dict(symbol='PXD.US',date='2022-09-02',kind='dividend',amount=8.57,pay_date='2022-09-16',record_date='2022-09-06',components=[dict(fixed=1.10,variable=7.47)],source=r['url'],source_file=r['path'],source_sha256=r['sha256'],known_at_model=known.isoformat(),sec_acceptance_at=accepted,sec_index=str(index),sec_index_sha256=sha(index),availability_model='Exact original 10-Q accession acceptance +1h; present source vintage and broker payment not certified',broker_payment_certified=False))
    r=next(r for r in read(folder/'BBWI_receipts.json') if r['name']=='BBWI_cash');assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256'];t=' '.join(r['text'].split());i=t.index('declaration of its regular quarterly');clause=t[i:i+240]
    for x in ['$0.15','Sept. 3, 2021','Aug. 20, 2021']:assert x in clause
    assert 'August 6, 2021' in t
    events.append(dict(symbol='BBWI.US',date='2021-08-19',kind='dividend',amount=.15,pay_date='2021-09-03',record_date='2021-08-20',source=r['url'],source_file=r['path'],source_sha256=r['sha256'],known_at_model=(pd.Timestamp('2021-08-06 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC').isoformat(),availability_model='Original Aug6 issuer declaration, NY day end+1h; current-vintage conditional clock',broker_payment_certified=False))
    old=BASE/'runtime/inputs_v8';new=BASE/'runtime/inputs_v9';assert not new.exists();meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event];changes.append(dict(before=before,after=event))
    amendments=HERE/'cash_amendments_v5.json';save(amendments,dict(events=events,source_only_changes=True))
    for p in [Path(__file__),amendments]:hashes[str(p)]=sha(p)
    meta['source_and_input_hashes'].update(hashes);config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config));save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',dict(changes=changes,source_prepared_sha256=sha(old/'prepared.json'),quotes_scores_calendar_universe_costs_unchanged=True));print('ISSUER_CASH',len(events),'inputs_v9',flush=True)

if __name__=='__main__':main()
