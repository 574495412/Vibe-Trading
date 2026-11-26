"""Amend only held-path source gaps; preserve frozen selection and quote inputs."""
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals
from common import HERE, BASE, read, save, sha

def main():
    folder=HERE/'runtime/sources_v4';sources={r['name']:r for r in read(folder/'receipts.json')};events=[];hashes={}
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    def clock(day):return (pd.Timestamp(day+' 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC')
    def source(r):
        assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256']
        return dict(source=r['url'],source_file=r['path'],source_sha256=r['sha256'])
    specs=[('2022-05-05','2022-06-14',1.8,'2022-06-15','2022-06-30'),('2022-05-05','2022-07-14',.75,'2022-07-15','2022-07-29'),('2022-08-04','2022-09-14',1.5,'2022-09-15','2022-09-29'),('2022-09-29','2022-10-14',.75,'2022-10-17','2022-10-31'),('2022-11-03','2022-12-14',1.5,'2022-12-15','2022-12-30')]
    for release,ex,amount,record,pay in specs:
        r=sources['EOG_'+release];text=' '.join(r['text'].split())
        if release!='2022-09-29':
            # Select the dated declaration paragraph, not headline highlights.
            fragment=f'dividend of ${amount:.2f} per share on EOG'
            i=text.find(fragment,text.find('The Board of Directors'));assert i>=0
            clause=text[i:i+350]
        else:clause=text[text.index('has declared a dividend'):text.index('The indicated annual rate')]
        assert f'${amount:.2f}' in clause and pd.Timestamp(pay).strftime('%B %-d, %Y') in clause and pd.Timestamp(record).strftime('%B %-d, %Y') in clause
        assert cal.previous_session(record)==pd.Timestamp(ex) and clock(release)<cal.session_open(ex)
        events.append(dict(symbol='EOG.US',date=ex,kind='dividend',amount=amount,pay_date=pay,record_date=record,known_at_model=clock(release).isoformat(),availability_model='Original issuer dated declaration, NY day-end+1h; current-vintage dissemination uncertified',broker_payment_certified=False,**source(r)))
    r=read(folder/'IVZ_receipt.json');text=' '.join(r['text'].split());section=text[text.index('Common dividends declared:'):text.index('Preferred dividends declared:')]
    for phrase in ['$0.17','September 1, 2021','August 13, 2021','August 12, 2021']:assert phrase in section
    events.append(dict(symbol='IVZ.US',date='2021-08-12',kind='dividend',amount=.17,pay_date='2021-09-01',record_date='2021-08-13',known_at_model=clock('2021-07-27').isoformat(),availability_model='Original July27 company-authored release, day-end NY+1h; historical dissemination uncertified',ex_date_basis='Explicit issuer ex-date, common shares not preferred shares',broker_payment_certified=False,**source(r)))
    r=sources['FTNT_split_memo'];doc=read(folder/'FTNT_readback.json');assert doc['status']=='ok' and not doc['truncated'] and doc['pages_read']==doc['total_pages']==3
    for phrase in ['June 22, 2022','5 for 1 stock split','Ex-distribution Date is June 23, 2022']:assert phrase in doc['text']
    company=sources['FTNT_announcement'];assert 'five-for-one' in company['text'] and 'June 22, 2022' in company['text']
    source(company)
    events.append(dict(symbol='FTNT.US',date='2022-06-23',kind='split',ratio=5,known_at_model=clock('2022-06-22').isoformat(),availability_model='June22 OCC memo hosted by MIAX, day-end NY+1h; conditional current-vintage clock, not historical dissemination certification.',entitlement_basis='Issuer five-for-one announcement corroborated by effective-date OCC adjustment memo; underlying share multiplier is five, not option contract deliverable 100.',broker_delivery_certified=False,issuer_announcement=company['url'],**source(r)))
    old=BASE/'runtime/inputs_v7';new=BASE/'runtime/inputs_v8';assert not new.exists();meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event];changes.append(dict(before=before,after=event))
    amendments=HERE/'cash_amendments_v4.json';save(amendments,dict(events=events,source_only_changes=True))
    for p in [Path(__file__),amendments,folder/'FTNT_readback.json']:hashes[str(p)]=sha(p)
    meta['source_and_input_hashes'].update(hashes);config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config));save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',dict(changes=changes,source_prepared_sha256=sha(old/'prepared.json'),quotes_scores_calendar_universe_costs_unchanged=True));print('CASH_AND_SPLIT',len(events),'inputs_v8',flush=True)

if __name__=='__main__':main()
