"""Primary ordinary cash declarations on immutable original quote/score inputs."""
import re
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals
from bs4 import BeautifulSoup
from common import HERE, BASE, read, save, sha

DATE=r'([A-Za-z.]+\s+\d{1,2},\s*\d{4})'

def main():
    folder=HERE/'runtime/sources_v2'
    expected={(r['symbol'],r['date']) for r in read(BASE/'catalog.json')['ordinary_cash_rows']}
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    events=[];hashes={};not_cash_declarations=[]
    def make(symbol,text,release,source,path,digest):
        text=' '.join(text.split())
        amount=float(re.search(r'\$(\d+\.\d+) per share',text).group(1))
        pay=pd.Timestamp(re.search(r'payable(?: on)? '+DATE,text).group(1))
        record=pd.Timestamp(re.search(r'(?:record(?: as of)?(?: at the close of business(?: as of)?)? on|record as of the close of business as of|record as of the close of business on|record as of the close of business) '+DATE,text).group(1))
        ex=cal.previous_session(record)
        assert (symbol,str(ex.date())) in expected
        if pd.Timestamp(release).tzinfo is None:
            # A midnight feed field is not evidence of midnight publication.
            day=str(pd.Timestamp(release).date())
            known=(pd.Timestamp(day+' 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC')
        else:
            known=pd.Timestamp(release).tz_convert('UTC')+pd.Timedelta(hours=1)
        assert known<cal.session_open(ex)
        return {'symbol':symbol,'date':str(ex.date()),'kind':'dividend','amount':amount,'pay_date':str(pay.date()),'record_date':str(record.date()),'source':source,'source_file':str(path),'source_sha256':digest,'known_at_model':known.isoformat(),'availability_model':'Dated original issuer declaration: date-only fields use NY day-end+1h; explicit publisher ET uses +1h. Current-vintage capture, not historical feed certification.','ex_date_basis':'Frozen vendor ex-date crosschecked with record-date previous XNYS session','broker_payment_certified':False}
    for row in read(folder/'releases.json'):
        assert row['symbol']=='ALB' and row['status']==200 and sha(row['path'])==row['sha256']
        clock=re.match(r'([A-Za-z]{3} \d{1,2}, \d{4}), (\d{2}:\d{2}) ET',row['listing_title_clock'])
        assert clock
        release=pd.Timestamp(clock[1]+' '+clock[2],tz='America/New_York')
        text=row['text'].replace('as of Dec.','as of Dec.')
        # ALB's clause is "at the close of business as of ...".
        text=re.sub(r'to shareholders of record at the close of business as of', 'to stockholders of record on',text)
        events.append(make('ALB.US',text,release,row['url'],row['path'],row['sha256']))
        hashes[row['path']]=row['sha256']
    for symbol,prefix,issuer in [('HPQ.US','HPQ','HP Inc.'),('NUE.US','NUE','Nucor')]:
        path=folder/(prefix+'_public_news2021.json');receipt=read(path.with_suffix('.receipt.json'))
        assert receipt['status']==200 and sha(path)==receipt['sha256']
        rows=read(path)['GetPressReleaseListResult'];assert len(rows)<100
        identities=[r['PressReleaseId'] for r in rows];assert len(identities)==len(set(identities))
        for row in rows:
            if 'dividend' not in row['Headline'].lower():continue
            text=BeautifulSoup(row['Body'],'html.parser').get_text(' ',strip=True)
            assert issuer in text
            if not re.search(r'payable(?: on)? '+DATE,' '.join(text.split())):
                not_cash_declarations.append({'symbol':symbol,'title':row['Headline'],'reason':'No dated cash payment/record declaration; forecast or outlook is not a dividend entitlement'})
                continue
            text=re.sub(r'stockholders of record as of the close of business on','stockholders of record on',text)
            # NUE's December announcement first says the *increase* in cash.
            text=text.replace('stockholders of record on','stockholders of record on')
            events.append(make(symbol,text,pd.Timestamp(row['PressReleaseDate']),receipt['url'],path,receipt['sha256']))
        hashes[str(path)]=receipt['sha256']
    assert len(events)==12 and len({(e['symbol'],e['date']) for e in events})==12
    save(HERE/'cash_amendments_v2.json',{'events':events,'not_cash_declarations':not_cash_declarations,'source_only_changes':True,'raw_public_feed_midnight_not_treated_as_publication_time':True})
    old=BASE/'runtime/inputs_v5';new=BASE/'runtime/inputs_v6';new.mkdir(exist_ok=False)
    meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event]
        changes.append({'before':before,'after':event})
    meta['source_and_input_hashes'].update(hashes)
    for path in [HERE/'stage_more_cash.py',HERE/'cash_amendments_v2.json',folder/'NUE_evergreen.q4Api.min.js']:
        meta['source_and_input_hashes'][str(path)]=sha(path)
    config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config))
    save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',{'changes':changes,'quotes_scores_calendar_costs_universe_unchanged':True,'source_prepared_sha256':sha(old/'prepared.json')})
    print('MORE_PRIMARY_CASH',len(events),'inputs_v6',flush=True)

if __name__=='__main__':main()
