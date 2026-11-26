"""Stage the one Dayforce cash entitlement and keep the original account batch."""
from datetime import timedelta
from pathlib import Path
import re

from bs4 import BeautifulSoup

import pandas as pd

from backtest.engines.global_equity import GlobalEquityEngine
from common import HERE, read, save, sha


def main():
    old=HERE/'runtime/inputs_v4'
    out=HERE/'runtime/inputs_v5'
    prepared=read(old/'prepared.json')
    item=prepared['markets']['US']
    assert sha(old/'protocol.json')==prepared['protocol_sha256']==sha(HERE/'protocol.json')
    assert sha(item['base_config'])==item['base_config_sha256']
    config=read(item['base_config'])
    sources=read(HERE/'dayforce_sources.json')
    for row in sources.values():
        assert sha(row['path'])==row['sha256']
    assert sources['completion']['http']==sources['exchange']['http']==200
    def text(name):
        soup=BeautifulSoup(Path(sources[name]['path']).read_text(),'html.parser')
        return re.sub(r'\s+',' ',' '.join(soup.stripped_strings))
    completion=text('completion')
    exchange=text('exchange')
    assert 'completed its previously announced acquisition' in completion and '$70.00 in cash' in completion
    assert 'USD 70.00' in exchange and 'suspended from trading on February 04, 2026' in exchange
    idx_path=HERE/'runtime/dayforce_sources_v1/submissions.json'
    idx=read(idx_path)['filings']['recent']
    n=idx['accessionNumber'].index('0001140361-26-003628')
    assert idx['primaryDocument'][n]=='ef20064744_8k.htm' and idx['form'][n]=='8-K'
    publication=pd.Timestamp(idx['acceptanceDateTime'][n])
    assert publication==pd.Timestamp('2026-02-04T14:23:34Z')
    index_url='https://data.sec.gov/submissions/CIK0001725057.json'
    path=old/'US/quotes/CDAY.US.csv'
    assert sha(path)==item['input_hashes'][str(path)]
    frame=pd.read_csv(path,index_col=0,parse_dates=True)
    quote=frame[['open','high','low','close','volume']].dropna(how='all')
    assert quote.index[-1]==pd.Timestamp('2026-02-03') and quote.iloc[-1].gt(0).all()
    assert '2026-02-04' not in item['calendars']['monthly']['executions']
    actions=config['us_corporate_actions']
    (index,)=tuple(i for i,e in enumerate(actions) if e['symbol']=='CDAY.US' and e['kind']=='unsupported')
    previous=actions[index]
    assert previous['date']==previous['legal_date']=='2026-02-04' and previous['reason']=='CASH_MERGER'
    sec=sources['completion']['url']
    event=dict(symbol='CDAY.US',kind='merger',date='2026-02-04',legal_date='2026-02-04',last_trade_date='2026-02-03',
        amount=70.,pay_date=None,payment_status='unconfirmed',cash_currency='USD',
        us_known_cash_merger_contract=True,cash_entitlement_id='CDAY.US-2026-02-04-cash',
        completion_confirmed=True,source=sec,completion_source=sec,cash_amount_source=sec,
        completion_available_at=publication.isoformat(),availability_source=index_url,
        availability_model='SEC acceptance 09:23:34 ET with no extra modeled delay, corroborated by 08:50 ET issuer release. Exchange suspension and no rebalance on this date.')
    # Retain the stronger delay scenario as unresolved. Applying this clock at
    # the same open is rejected by the owning engine.
    actions[index]=dict(event,completion_available_at=(publication+timedelta(hours=1)).isoformat())
    try:
        GlobalEquityEngine(config,market='us')
    except ValueError as exc:
        assert 'earlier session-open' in str(exc),exc
        delayed=dict(event=actions[index],error=str(exc),status='unresolved_late_clock')
    else:
        raise AssertionError('Accepted one-hour-later publication clock at the same open')
    actions[index]=event
    GlobalEquityEngine(config,market='us')
    out.mkdir()
    for name in ('protocol.json','factor_receipts.json'):
        (out/name).write_bytes((old/name).read_bytes())
    save(out/'base_config.json',config)
    save(out/'dayforce_amendment.json',dict(previous=previous,event=event,sources=sources,one_hour_sensitivity=delayed,
         last_native_quote=quote.iloc[-1].to_dict(),settlement_date_verified=False,
         primary_research_clock='exact SEC acceptance; current data vintage and broker receipt unverified',
         sec_index=dict(url=index_url,path=str(idx_path),sha256=sha(idx_path),acceptance=publication.isoformat()),
         corroborating_public_issuer_timestamp='2026-02-04 08:50 America/New_York',
         unconfirmed_principal_locked=True,
         only_one_event_replaced=True,rebalance_on_processing_day=False,scores_and_quotes_unchanged=True))
    item.update(base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'))
    owners=[Path(__file__),HERE/'dayforce_sources.json',out/'dayforce_amendment.json',idx_path]
    owners += [Path(row['path']) for row in sources.values()]
    prepared['source_and_input_hashes'].update({str(path):sha(path) for path in owners})
    save(out/'prepared.json',prepared)
    print('STAGED CDAY',event['amount'],event['completion_available_at'],'conditional known principal')


if __name__=='__main__':
    main()
