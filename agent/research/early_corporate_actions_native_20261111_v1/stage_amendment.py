"""Replace only verified missing action contracts; preserve all old scores and runs."""
from datetime import datetime
from bs4 import BeautifulSoup
from common import HERE, read, save, sha

def main():
    folder=HERE/'runtime/targeted_sources_v1'
    path=folder/'FDX_history.html'
    receipt=read(path.with_suffix('.json'))
    assert receipt['status']==200 and sha(path)==receipt['sha256']
    expected={(r['symbol'],r['date']) for r in read(HERE/'catalog.json')['ordinary_cash_rows']}
    amendment=read(HERE/'verified_event_amendments_v1.json')
    for tr in BeautifulSoup(path.read_bytes(),'html.parser').find_all('tr'):
        cells=[c.get_text(' ',strip=True) for c in tr.find_all('td')]
        if len(cells)!=6:
            continue
        try:
            declared,ex,record,pay=[datetime.strptime(x,'%m-%d-%y').date().isoformat() for x in cells[:4]]
        except ValueError:
            continue
        if not '2021-01-01'<=ex<='2022-12-31' or ('FDX.US',ex) not in expected:
            continue
        assert declared<ex<=record<=pay and cells[5]=='U.S. Currency'
        amount=float(cells[4].replace('$','').replace(',',''))
        assert amount>0
        amendment['events'].append({'symbol':'FDX.US','date':ex,'kind':'dividend','amount':amount,'pay_date':pay,'source':receipt['url'],'source_file':str(path),'source_sha256':receipt['sha256'],'record_date':record,'declaration_date':declared,'source_clock_contract':'Retrospective issuer declaration date, conservative stated NY day end plus one hour before ex-date; source vintage uncertified','broker_payment_certified':False})
    assert len({(r['symbol'],r['date']) for r in amendment['events']})==len(amendment['events'])
    save(HERE/'verified_event_amendments_v2.json',amendment)
    old=HERE/'runtime/inputs_v1'
    new=HERE/'runtime/inputs_v2'
    new.mkdir(exist_ok=False)
    meta=read(old/'prepared.json')
    cfg=read(meta['markets']['US']['base_config'])
    changes=[]
    for event in amendment['events']:
        key=event['symbol'],event['date']
        before=[r for r in cfg['us_corporate_actions'] if (r['symbol'],r['date'])==key]
        assert len(before)==1
        cfg['us_corporate_actions']=[r for r in cfg['us_corporate_actions'] if (r['symbol'],r['date'])!=key]+[event]
        assert sha(event['source_file'])==event['source_sha256']
        meta['source_and_input_hashes'][event['source_file']]=event['source_sha256']
        changes.append({'old':before,'new':event})
    base=new/'base_config.json'
    save(base,cfg)
    meta['markets']['US'].update(base_config=str(base),base_config_sha256=sha(base))
    for p in [HERE/'verified_event_amendments_v2.json',HERE/'stage_amendment.py']:
        meta['source_and_input_hashes'][str(p)]=sha(p)
    save(new/'prepared.json',meta)
    save(new/'protocol.json',read(old/'protocol.json'))
    save(new/'factor_receipts.json',read(old/'factor_receipts.json'))
    save(new/'input_amendment.json',{'changes':changes,'source_prepared_sha256':sha(old/'prepared.json'),'scores_prices_universe_costs_calendar_unchanged':True,'original_failed_accounts_retained':True})
    print('SOURCE_AMENDMENTS',len(changes),flush=True)

if __name__=='__main__':
    main()
