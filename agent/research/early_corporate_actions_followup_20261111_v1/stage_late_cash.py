"""Late original PXD filing and reinstated TPR cash dividend."""
from pathlib import Path
import pandas as pd
from common import HERE,BASE,read,save,sha

def main():
    folder=HERE/'runtime/sources_v6';events=[];hashes={}
    r=read(folder/'PXD_q3_receipt.json');assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256']
    t=r['text'];i=t.index('On October 27, 2022, the board');clause=t[i:i+390]
    for x in ['$ 1.10','$ 4.61','December 15, 2022','November 30, 2022']:assert x in clause
    assert sha(r['index_path'])==r['index_sha256'];hashes[r['index_path']]=r['index_sha256'];accepted=r['filing']['acceptanceDateTime'];known=pd.Timestamp(accepted)+pd.Timedelta(hours=1);assert known<pd.Timestamp('2022-11-29 09:30',tz='America/New_York')
    events.append(dict(symbol='PXD.US',date='2022-11-29',kind='dividend',amount=5.71,pay_date='2022-12-15',record_date='2022-11-30',components=[dict(fixed=1.10,variable=4.61)],source=r['url'],source_file=r['path'],source_sha256=r['sha256'],known_at_model=known.isoformat(),sec_acceptance_at=accepted,sec_index=r['index_path'],sec_index_sha256=r['index_sha256'],availability_model='Exact original 10-Q accession acceptance +1h; present source vintage and broker payment not certified',broker_payment_certified=False))
    r=read(folder/'TPR_receipt.json');assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256'];t=r['text'];i=t.index('quarterly cash dividend');clause=t[i:i+330]
    for x in ['$0.25','September 27, 2021','September 7, 2021']:assert x in clause
    assert 'August 19, 2021' in t
    events.append(dict(symbol='TPR.US',date='2021-09-03',kind='dividend',amount=.25,pay_date='2021-09-27',record_date='2021-09-07',source=r['url'],source_file=r['path'],source_sha256=r['sha256'],known_at_model=(pd.Timestamp('2021-08-19 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC').isoformat(),availability_model='Original Aug19 issuer declaration, NY day end+1h; current-vintage conditional clock',broker_payment_certified=False))
    old=BASE/'runtime/inputs_v9';new=BASE/'runtime/inputs_v10';assert not new.exists();meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event];changes.append(dict(before=before,after=event))
    amendments=HERE/'cash_amendments_v6.json';save(amendments,dict(events=events,source_only_changes=True))
    for p in [Path(__file__),amendments]:hashes[str(p)]=sha(p)
    meta['source_and_input_hashes'].update(hashes);config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config));save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',dict(changes=changes,source_prepared_sha256=sha(old/'prepared.json'),quotes_scores_calendar_universe_costs_unchanged=True));print('LATE_CASH',len(events),'inputs_v10',flush=True)

if __name__=='__main__':main()
