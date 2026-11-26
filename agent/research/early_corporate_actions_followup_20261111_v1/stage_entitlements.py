"""Source-only entitlement repair, with a nonselectable, real quoted child."""
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import re
import pandas as pd
import yaml
import exchange_calendars as xcals
from bs4 import BeautifulSoup
from common import HERE, BASE, read, save, sha

def main():
    folder=HERE/'runtime/sources_v3'
    receipts={r['name']:r for r in read(folder/'receipts.json')}
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    expected={(r['symbol'],r['date']) for r in read(BASE/'catalog.json')['ordinary_cash_rows']}
    events=[];hashes={};parts=defaultdict(list)
    def known(day):
        return (pd.Timestamp(str(pd.Timestamp(day).date())+' 23:59:59',tz='America/New_York')+pd.Timedelta(hours=1)).tz_convert('UTC')
    def cash(symbol,amount,record,pay,release,receipt,components=None):
        record=pd.Timestamp(record)
        # T+2-era non-session record date: use preceding session as record
        # anchor, then its previous session, and require vendor agreement.
        anchor=cal.date_to_session(record,direction='previous');ex=cal.previous_session(anchor)
        assert (symbol,str(ex.date())) in expected
        assert known(release)<cal.session_open(ex)
        assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256']
        hashes[receipt['path']]=receipt['sha256']
        return dict(symbol=symbol,date=str(ex.date()),kind='dividend',amount=float(amount),record_date=str(record.date()),pay_date=str(pd.Timestamp(pay).date()),source=receipt['url'],source_file=receipt['path'],source_sha256=receipt['sha256'],known_at_model=known(release).isoformat(),components=components or [],availability_model='Original dated declaration or issuer history declaration date, NY day end +1h. Current source vintage and dissemination uncertified.',ex_date_basis='Frozen vendor ex-date agrees with prior XNYS session of record session anchor; non-session record rolls back first. This is a conditional date crosscheck, not issuer or exchange ex-date certification.',broker_payment_certified=False)
    r=receipts['DVN_history'];soup=BeautifulSoup(Path(r['path']).read_bytes(),'html.parser')
    for tr in soup.select('tr'):
        c=[x.get_text(' ',strip=True) for x in tr.select('td')]
        if len(c)!=7 or c[0] not in {'Q1','Q2','Q3','Q4'}:continue
        if pd.Timestamp(c[3]).year not in {2021,2022}:continue
        amounts=[Decimal(v.replace('$','')) if v else Decimal(0) for v in c[4:]]
        assert amounts[0]==sum(amounts[1:])
        parts[(c[2],c[3])].append(dict(declared=c[1],total=str(amounts[0]),fixed=str(amounts[1]),variable=str(amounts[2])))
    assert len(parts)==8 and sum(map(len,parts.values()))==9
    for (record,pay),components in parts.items():
        event=cash('DVN.US',sum(Decimal(c['total']) for c in components),record,pay,max(pd.Timestamp(c['declared']) for c in components),r,components)
        events.append(event)
    assert next(e for e in events if e['date']=='2021-03-12')['amount']==.30
    corroboration=receipts['DVN_cash'];assert corroboration['status']==200 and sha(corroboration['path'])==corroboration['sha256']
    assert '$0.49' in corroboration['text'] and '$0.11' in corroboration['text'] and '$0.38' in corroboration['text']
    hashes[corroboration['path']]=corroboration['sha256']
    r=receipts['EOG_cash'];text=r['text'];section=text[text.index('Regular Dividend and Special Dividend'):text.index('2021 ESG Performance and 2022 Capital Program',text.index('Regular Dividend and Special Dividend'))]
    clauses=re.findall(r'declared a (?:special )?dividend of \$(\d+\.\d+) per share.*?(?:special dividend|dividend) will be payable ([A-Za-z]+ \d+, \d{4})\s*,? to stockholders of record as of ([A-Za-z]+ \d+, \d{4})',section)
    assert len(clauses)==2
    for amount,pay,record in clauses:events.append(cash('EOG.US',Decimal(amount),record,pay,'2022-02-24',r))
    assert {(e['date'],e['amount']) for e in events if e['symbol']=='EOG.US'}=={('2022-03-14',1.),('2022-04-13',.75)}
    r=read(folder/'BBWI_approved_spinoff.receipt.json');assert r['status']==200 and sha(r['path'])==r['sha256']
    texts=[]
    for pages in ['1-3','4-6','7-9']:
        path=folder/f'BBWI_readback_{pages}.json';doc=read(path)
        assert doc['status']=='ok' and not doc['truncated'] and doc['pages_read']==3
        texts.append(doc['text']);hashes[str(path)]=sha(path)
    text=' '.join(' '.join(texts).split())
    for phrase in ['July 9, 2021','one share of Victoria’s Secret common stock for every three shares','August 2, 2021','August 3, 2021']:
        assert phrase in text,phrase
    events.append(dict(symbol='BBWI.US',date='2021-08-03',kind='distribution',child='VSCO.US',ratio=1/3,amount=0,source=r['url'],source_file=r['path'],source_sha256=r['sha256'],known_at_model=known('2021-07-09').isoformat(),availability_model='Original dated July9 approved distribution, day-end NY+1h. Conditional current-vintage legal contract; completion corroborated separately.',legal_ratio_numerator=1,legal_ratio_denominator=3,parent_shares_unchanged=True,record_date='2021-07-22',delivery_contract='Existing native research model: effective-session child delivery and next-session liquidation including fractional sleeve. Issuer actual fractional cash-in-lieu proceeds and broker custody delivery are unverified.',broker_delivery_certified=False))
    hashes[r['path']]=r['sha256']
    identity=read(HERE/'runtime/sources_v1/BBWI_identity_receipt.json');assert sha(identity['path'])==identity['sha256'];hashes[identity['path']]=identity['sha256']
    old=BASE/'runtime/inputs_v6';new=BASE/'runtime/inputs_v7';assert not new.exists()
    meta=read(old/'prepared.json');market=meta['markets']['US'];cfg=read(market['base_config']);changes=[]
    for event in events:
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event];changes.append(dict(before=before,after=event))
    quote=read(HERE/'child_quote_receipt.json');assert sha(quote['path'])==quote['sha256']
    child=pd.read_csv(quote['path'],index_col=0,parse_dates=True)
    grid=cal.sessions_in_range('2021-08-03','2022-12-30');assert child.index.equals(grid) and len(child)==357
    assert child.notna().all().all() and (child>0).all().all()
    invalid=(child.high<child[['open','low','close']].max(axis=1))|(child.low>child[['open','high','close']].min(axis=1))
    bad=child[invalid].copy();bad.index=bad.index.strftime('%Y-%m-%d')
    quality=dict(raw_rows=len(child),invalid_ohlc_rows=bad.reset_index().to_dict('records'),admitted_dates=['2021-08-03','2021-08-04'],scope='Only effective-session delivery and next-session sale quotes admitted. Remaining raw rows retained for diagnostics, excluded from this entitlement-only input. No repair or forward filling.')
    child=child.loc['2021-08-03':'2021-08-04'].copy()
    assert len(child)==2 and not invalid.reindex(child.index).any()
    bridge=yaml.safe_load(Path(market['bridge']).read_text());original_sources=len(bridge['sources']);assert original_sources==496 and len(cfg['codes'])==496
    fields=list(bridge['sources'][0]['columns'])
    for field in fields:child[field]=child.index.isin(pd.to_datetime(market['calendars']['monthly']['decisions'])).astype(int) if field=='decision_monthly' else float('nan')
    assert child[[f for f in fields if f.startswith('score_')]].isna().all().all()
    path=new/'inputs/VSCO.US.csv';path.parent.mkdir(parents=True);child.to_csv(path,index_label='date')
    bridge['sources'].append(dict(symbol='VSCO.US',type='csv',path=str(path),columns={f:f for f in fields}))
    bridge_path=new/'data_bridge.yaml';bridge_path.write_text(yaml.safe_dump(bridge))
    cfg['codes']=sorted(cfg['codes']+['VSCO.US']);config=new/'base_config.json';save(config,cfg)
    market.update(bridge=str(bridge_path),bridge_sha256=sha(bridge_path),base_config=str(config),base_config_sha256=sha(config));market['input_hashes'][str(path)]=sha(path)
    hashes[quote['path']]=quote['sha256']
    amendments=HERE/'entitlement_amendments.json';save(amendments,dict(events=events,child_quote=quote,child_quality=quality,selection_universe_unchanged=True,child_is_entitlement_only=True,current_vintage_certified=False))
    for path in [Path(__file__),amendments,HERE/'child_quote_receipt.json']:hashes[str(path)]=sha(path)
    meta['source_and_input_hashes'].update(hashes)
    save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',dict(changes=changes,source_prepared_sha256=sha(old/'prepared.json'),original_496_inputs_unchanged=True,child_quote_sessions=len(child),child_selectable=False))
    print('ENTITLEMENTS',len(events),'cash',len(events)-1,'child sessions',len(child),'inputs_v7',flush=True)

if __name__=='__main__':main()
