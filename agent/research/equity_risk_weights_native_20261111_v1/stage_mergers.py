"""Admit three sourced cash principals and Hologic's separate contingent right."""
from datetime import timedelta
from pathlib import Path

import pandas as pd
import yaml

from backtest.engines.global_equity import GlobalEquityEngine
from capture_mergers import fetch
from common import HERE, read, save, sha

TERMS={
    'ATVI':('2023-10-13','2023-10-12',95.),
    'JNPR':('2025-07-02','2025-07-01',40.),
    'HOLX':('2026-04-07','2026-04-06',76.),
    'SEE':('2026-04-09','2026-04-08',42.15),
}
RIGHTS='https://www.sec.gov/Archives/edgar/data/859737/000119312526144632/d135035dex101.htm'


def main():
    prior=HERE/'runtime/inputs_base'
    out=HERE/'runtime/inputs_corrected'
    prep=read(prior/'prepared.json')
    item=prep['markets']['US']
    assert sha(item['base_config'])==item['base_config_sha256']
    cfg=read(item['base_config'])
    sources=read(HERE/'merger_sources.json')
    signed_path=HERE/'holx_signed_cvr.json'
    signed=read(signed_path) if signed_path.exists() else fetch(HERE/'runtime/merger_sources','HOLX_signed_cvr',RIGHTS)
    assert signed['http']==200 and signed['url']==RIGHTS,signed
    if not signed_path.exists():
        save(signed_path,signed)
    docs=sources['sources']
    docs['HOLX_signed_cvr']=signed
    for record in docs.values():
        if record.get('path'):
            assert sha(record['path'])==record['sha256']
    def text(label):
        record=docs[label]
        assert record['http']==200,label
        return Path(record['path']).with_suffix('.txt').read_text()
    cvrs=text('HOLX_signed_cvr').lower()
    assert 'contingent value right' in cvrs and '$1.50' in cvrs and 'section 2.2 nontransferable' in cvrs
    assert 'up to $3' in text('HOLX_release')
    nasdaq=text('HOLX_nasdaq')
    assert 'Monday, April 6, 2026' in nasdaq and 'closed prior to the market open on April 7, 2026' in nasdaq
    actions=cfg['us_corporate_actions']
    bridge=yaml.safe_load(Path(item['bridge']).read_text())
    quotes={row['symbol']:row['path'] for row in bridge['sources']}
    changes={}
    for ticker,(legal,last,amount) in TERMS.items():
        symbol=ticker+'.US'
        (filing,)=tuple(row for row in sources['filing_rows'][ticker] if '2.01' in row['items'])
        assert filing['filingDate']==legal and filing['source_name']==ticker+'_close'
        acceptance=pd.Timestamp(filing['acceptanceDateTime'])
        assert acceptance.tz_convert('America/New_York').date().isoformat()==legal
        open_at=pd.Timestamp(legal+' 09:30',tz='America/New_York')
        assert acceptance<=open_at
        assert acceptance+timedelta(hours=1)>open_at
        assert legal not in item['calendars']['monthly']['executions']
        content=text(filing['source_name'])
        assert f'{amount:.2f}' in content and 'cash' in content.lower(),ticker
        quote_path=quotes[symbol]
        assert sha(quote_path)==item['input_hashes'][quote_path]
        price=pd.read_csv(quote_path,index_col=0)[['open','high','low','close','volume']].dropna(how='all')
        assert price.index[-1]==last and price.iloc[-1].gt(0).all()
        (position,)=tuple(i for i,e in enumerate(actions) if e['symbol']==symbol and e['kind']=='merger')
        original=actions[position]
        assert original['date']==legal and original['amount']==amount and not original.get('pay_date')
        src=docs[filing['source_name']]['url']
        model='Exact completed SEC acceptance timestamp with no additional modeled delay; no portfolio rebalance on this session'
        amended=dict(symbol=symbol,kind='merger',date=legal,legal_date=legal,last_trade_date=last,
            amount=amount,pay_date=None,payment_status='unconfirmed',cash_currency='USD',source=src,
            completion_source=src,cash_amount_source=src,completion_confirmed=True,
            completion_available_at=acceptance.isoformat(),availability_model=model,
            availability_source=docs[ticker+'_index']['url'])
        if ticker=='HOLX':
            amended.update(us_contingent_merger_contract=True,notice_date=last,
                rights_source=RIGHTS,rights_id='HOLX.US-2026-04-07-CVR',
                right_transferable=False,right_units_per_share=1.,right_max_cash=3.,right_scenario_mark=0.,
                valuation_scenario_source='Frozen zero valuation; separate contractual ceiling sensitivity',
                exchange_notice_source=docs['HOLX_nasdaq']['url'])
        else:
            amended.update(us_known_cash_merger_contract=True,cash_entitlement_id=f'{symbol}-{legal}-cash')
        actions[position]=amended
        changes[symbol]=dict(original=original,amended=amended,filing=filing,
                             one_hour_late_at_open=True,one_hour_clock=(acceptance+timedelta(hours=1)).isoformat(),
                             source_quote=price.iloc[-1].to_dict())
    GlobalEquityEngine(cfg,market='us')
    out.mkdir()
    for name in ('protocol.json','factor_receipts.json'):
        (out/name).hardlink_to(prior/name)
    save(out/'base_config.json',cfg)
    save(out/'amendment.json',dict(changes=changes,fixed_cash_buying_power=0,
         actual_receipt_dates_verified=False,native_contract_reused=True,source_docs=docs,
         strict_one_hour_variant_status='Unresolved at same open, using direct SEC acceptance timestamps in main cases'))
    item.update(base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'))
    deps=[Path(__file__),HERE/'merger_sources.json',HERE/'holx_signed_cvr.json',out/'amendment.json']
    deps += [Path(record['path']) for record in docs.values() if record.get('path')]
    prep['source_and_input_hashes'].update({str(path):sha(path) for path in deps})
    save(out/'prepared.json',prep)
    print('STAGED',[(s,c['amended']['amount'],c['amended']['completion_available_at']) for s,c in changes.items()])


if __name__=='__main__':
    main()
