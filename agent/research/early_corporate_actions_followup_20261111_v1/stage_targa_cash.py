"""Original Targa common-share dividends; preferred-share cash is excluded."""
from pathlib import Path
import re
import pandas as pd
import exchange_calendars as xcals
from common import HERE,BASE,read,save,sha

def main():
    folder=HERE/'runtime/sources_v7';events=[];hashes={};cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    date=r'([A-Za-z.]+ \d{1,2}, \d{4})'
    for r in read(folder/'TRGP_declarations.json'):
        if not r['name'].startswith('declaration'):continue
        assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256'];t=' '.join(r['text'].split());i=t.index('quarterly cash dividend of');clause=t[i:t.index('Targa also announced',i)] if 'Targa also announced' in t[i:] else t[i:i+500]
        amount=float(re.search(r'\$(\d+\.\d+) per common share',clause)[1]);pay=pd.Timestamp(re.search(r'will be paid '+date,clause)[1]);record=pd.Timestamp(re.search(r'close of business on '+date,clause)[1]);release=pd.Timestamp(re.search(r'HOUSTON\s*,\s*'+date,t)[1]);ex=cal.previous_session(record);known=(pd.Timestamp(str(release.date())+' 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC');assert known<cal.session_open(ex)
        events.append(dict(symbol='TRGP.US',date=str(ex.date()),kind='dividend',amount=amount,pay_date=str(pay.date()),record_date=str(record.date()),source=r['url'],source_file=r['path'],source_sha256=r['sha256'],known_at_model=known.isoformat(),availability_model='Original issuer dated common-share declaration, NY day end+1h; current-vintage conditional clock',preferred_dividend_excluded=True,broker_payment_certified=False))
    assert len(events)==5 and len({e['date'] for e in events})==5
    old=BASE/'runtime/inputs_v10';new=BASE/'runtime/inputs_v11';assert not new.exists();meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event];changes.append(dict(before=before,after=event))
    amendments=HERE/'cash_amendments_v7.json';save(amendments,dict(events=events,source_only_changes=True))
    for p in [Path(__file__),amendments,folder/'TRGP_declarations.json']:hashes[str(p)]=sha(p)
    meta['source_and_input_hashes'].update(hashes);config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config));save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',dict(changes=changes,source_prepared_sha256=sha(old/'prepared.json'),quotes_scores_calendar_universe_costs_unchanged=True));print('TARGA_CASH',len(events),'inputs_v11',flush=True)

if __name__=='__main__':main()
