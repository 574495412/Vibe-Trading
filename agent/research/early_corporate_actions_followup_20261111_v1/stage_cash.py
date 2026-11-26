"""Known primary nominal cash; retain all unresolved share events and source versions."""
import re
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals
from common import HERE, BASE, read, save, sha

def main():
    folder=HERE/'runtime/sources_v1'
    receipts=read(folder/'receipts_expanded.json')
    expected={(r['symbol'],r['date']) for r in read(BASE/'catalog.json')['ordinary_cash_rows']}
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    events=[]
    for row in receipts:
        if not row.get('body_text'):
            continue
        assert row['status']==200 and sha(row['path'])==row['sha256']
        text=' '.join(row['body_text'].split())
        assert 'Marathon Oil Corporation' in text and 'Marathon Petroleum' not in text
        amount=int(re.search(r'declared a dividend of (\d+) cents per share',text).group(1))/100
        pay=pd.Timestamp(re.search(r'dividend is payable on ([A-Za-z.]+\s+\d{1,2},\s*\d{4})',text).group(1))
        record=pd.Timestamp(re.search(r'stockholders of record on ([A-Za-z.]+\s+\d{1,2},\s*\d{4})',text).group(1))
        ex=cal.previous_session(record)
        clock=re.match(r'([A-Za-z]{3} \d{1,2}, \d{4}), (\d{2}:\d{2}) ET',row['listing_title_clock'])
        assert clock
        release=pd.Timestamp(clock[1]+' '+clock[2],tz='America/New_York').tz_convert('UTC')
        known=release+pd.Timedelta(hours=1)
        assert known<cal.session_open(ex) and ('MRO.US',str(ex.date())) in expected
        events.append({'symbol':'MRO.US','date':str(ex.date()),'kind':'dividend','amount':amount,'pay_date':str(pay.date()),'record_date':str(record.date()),'source':row['url'],'source_file':row['path'],'source_sha256':row['sha256'],'release_at_publisher_listing':release.isoformat(),'known_at_model':known.isoformat(),'availability_model':'Current company-authored PRNewswire listing timestamp +1h; historical dissemination/vintage uncertified','issuer_identity':'Marathon Oil Corporation NYSE MRO; not Marathon Petroleum MPC','ex_date_basis':'Frozen vendor ex-date matches previous XNYS session before issuer record date','broker_payment_certified':False})
    pdf=next(r for r in read(folder/'receipts.json') if r['name']=='BBWI_LB_cash')
    readback=read(folder/'BBWI_LB_readback.json');text=readback['text']
    assert pdf['status']==200 and sha(pdf['path'])==pdf['sha256']
    assert readback['status']=='ok' and not readback['truncated'] and '$0.15' in text and 'June 18, 2021' in text and 'June 4, 2021' in text and 'May 21, 2021' in text and 'NYSE: LB' in text
    identity=read(folder/'BBWI_identity_receipt.json')
    assert identity['status']==200 and sha(identity['path'])==identity['sha256']
    known=(pd.Timestamp('2021-05-21 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC')
    assert known<cal.session_open('2021-06-03')
    assert ('BBWI.US','2021-06-03') in expected
    events.append({'symbol':'BBWI.US','date':'2021-06-03','kind':'dividend','amount':.15,'pay_date':'2021-06-18','record_date':'2021-06-04','source':pdf['url'],'source_file':pdf['path'],'source_sha256':pdf['sha256'],'known_at_model':known.isoformat(),'availability_model':'Original May21 L Brands announcement day end NY +1h; historical vintage uncertified','historical_ticker':'LB','identity_source':identity['url'],'identity_file':identity['path'],'identity_sha256':identity['sha256'],'identity_contract':'Fixed BBWI.US research label refers to L Brands parent before Aug3,2021; same renamed parent per issuer. VSCO remains a separate child, not a price-factor share multiplier.','ex_date_basis':'Frozen vendor June3 crosschecked with issuer June4 record date','broker_payment_certified':False})
    assert len(events)==9
    save(HERE/'cash_amendments.json',{'events':events,'source_only_changes':True,'same_signal_parameters_and_universe':True,'separate_BBWI_distribution_not_admitted_by_this_cash_patch':True})
    old=BASE/'runtime/inputs_v4';new=BASE/'runtime/inputs_v5';new.mkdir(exist_ok=False)
    meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key]
        assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event]
        changes.append({'before':before,'after':event})
        meta['source_and_input_hashes'][event['source_file']]=event['source_sha256']
    for p in [HERE/'stage_cash.py',HERE/'cash_amendments.json',Path(identity['path']),folder/'BBWI_LB_readback.json']:
        meta['source_and_input_hashes'][str(p)]=sha(p)
    config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config))
    save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'))
    save(new/'input_amendment.json',{'changes':changes,'source_prepared_sha256':sha(old/'prepared.json'),'quotes_scores_calendar_costs_universe_unchanged':True})
    print('CASH_PATCH',len(events),'primary events, inputs_v5',flush=True)

if __name__=='__main__':main()
