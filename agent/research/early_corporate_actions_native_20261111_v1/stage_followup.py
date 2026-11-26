"""Apply captured PWR/FCX primary source events, with conservative date clocks."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import re
import pandas as pd
import exchange_calendars as xcals
from bs4 import BeautifulSoup
from common import HERE, read, save, sha

def main():
    folder=HERE/'runtime/targeted_sources_v2'
    receipts=read(folder/'receipts.json')
    expected={(r['symbol'],r['date']) for r in read(HERE/'catalog.json')['ordinary_cash_rows']}
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    events=[]
    for receipt in receipts:
        if not receipt['name'].startswith('PWR_') or receipt['name'] in ['PWR_page11','PWR_page12']:
            continue
        assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256']
        text=receipt['text_extract']
        publication=re.search(r'HOUSTON\s*,\s*([A-Za-z.]+\s+\d{1,2},\s*2021)',text).group(1).replace('Dec.','December').replace('Aug.','August')
        declared=pd.Timestamp(publication).date().isoformat()
        record=re.search(r'record as of ([A-Za-z]+ \d{1,2}, \d{4})',text).group(1)
        pay=re.search(r'payable on ([A-Za-z]+ \d{1,2}, \d{4})',text).group(1)
        record=pd.Timestamp(record);ex=cal.previous_session(record)
        assert ('PWR.US',str(ex.date())) in expected
        amount=float(re.search(r'stockholders of \$([\d.]+) per share',text).group(1))
        known=(pd.Timestamp(declared+' 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC')
        assert known<cal.session_open(ex)
        events.append({'symbol':'PWR.US','date':str(ex.date()),'kind':'dividend','amount':amount,'pay_date':str(pd.Timestamp(pay).date()),'source':receipt['url'],'source_file':receipt['path'],'source_sha256':receipt['sha256'],'record_date':str(record.date()),'publication_date':declared,'known_at_model':known.isoformat(),'availability_model':'Current primary publication date, conservative NY day end +1h; historical vintage uncertified','ex_date_basis':'Frozen vendor ex-date equals prior XNYS session before issuer record date','payment_contract':'Scheduled issuer payment date, native next-session release model; not broker receipt'})
    receipt=next(r for r in receipts if r['name']=='FCX_history')
    assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256']
    grouped=defaultdict(list)
    for tr in BeautifulSoup(open(receipt['path']).read(),'html.parser').find_all('tr'):
        cells=[c.get_text(' ',strip=True) for c in tr.find_all('td')]
        if len(cells)!=5:
            continue
        try:
            declared,record,pay=[datetime.strptime(c,'%m/%d/%y').date().isoformat() for c in cells[:3]]
        except ValueError:
            continue
        if not '2021-01-01'<=record<='2022-12-31':
            continue
        ex=cal.previous_session(record)
        if ('FCX.US',str(ex.date())) not in expected:
            continue
        grouped[(str(ex.date()),record,pay,declared)].append({'amount':str(Decimal(cells[3].replace('$','').strip())),'type':cells[4]})
    for (ex,record,pay,declared),components in grouped.items():
        known=(pd.Timestamp(declared+' 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC')
        assert known<cal.session_open(ex)
        events.append({'symbol':'FCX.US','date':ex,'kind':'dividend','amount':float(sum(Decimal(r['amount']) for r in components)),'pay_date':pay,'source':receipt['url'],'source_file':receipt['path'],'source_sha256':receipt['sha256'],'record_date':record,'declaration_date':declared,'known_at_model':known.isoformat(),'availability_model':'Retrospective issuer declaration-date model, not timestamp/vintage certification; first event corroborated by original 2021-03-24 press release','components':components,'ex_date_basis':'Frozen vendor ex-date crosschecked with record-date prior XNYS session','broker_payment_certified':False})
    # Primary first FCX announcement independently corroborates the first row.
    first=next(r for r in receipts if r['name']=='FCX_first')
    assert first['status']==200 and sha(first['path'])==first['sha256']
    text=BeautifulSoup(open(first['path']).read(),'html.parser').get_text(' ',strip=True)
    assert '$0.075' in text and 'May 3, 2021' in text and 'April 15, 2021' in text
    save(HERE/'verified_event_amendments_v3.json',{'events':events,'first_FCX_primary':first,'no_signal_parameter_or_universe_change':True})
    old=HERE/'runtime/inputs_v2'
    new=HERE/'runtime/inputs_v3'
    new.mkdir(exist_ok=False)
    meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date']
        before=[r for r in cfg['us_corporate_actions'] if (r['symbol'],r['date'])==key]
        assert len(before)==1
        cfg['us_corporate_actions']=[r for r in cfg['us_corporate_actions'] if (r['symbol'],r['date'])!=key]+[event]
        changes.append({'old':before,'new':event})
        meta['source_and_input_hashes'][event['source_file']]=event['source_sha256']
    path=new/'base_config.json';save(path,cfg)
    meta['markets']['US'].update(base_config=str(path),base_config_sha256=sha(path))
    for path in [HERE/'verified_event_amendments_v3.json',HERE/'stage_followup.py']:
        meta['source_and_input_hashes'][str(path)]=sha(path)
    save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'))
    save(new/'input_amendment.json',{'changes':changes,'source_prepared_sha256':sha(old/'prepared.json'),'scores_prices_universe_costs_calendar_unchanged':True})
    print('PRIMARY_FOLLOWUP_EVENTS',len(events),flush=True)

if __name__=='__main__':
    main()
