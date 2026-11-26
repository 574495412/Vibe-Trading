"""Authenticate prior inputs and attach sourced, explicitly conditional cash contracts."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
import numpy as np
import pandas as pd
import yaml
from common import HERE, ROOT, read, save, sha
sys.path.insert(0, str(ROOT / 'agent'))
from backtest.engines.global_equity import GlobalEquityEngine


def main():
    out = HERE / 'runtime/inputs_v1'; out.mkdir(exist_ok=False)
    source = HERE.parent / 'intraday_momentum_native_20261111_v1'
    old = read(source / 'ablation/runtime/inputs_v1/prepared.json')
    item = deepcopy(old['markets']['US'])
    for key, digest in [('bridge', 'bridge_sha256'), ('base_config', 'base_config_sha256')]: assert sha(item[key]) == item[digest]
    for path, digest in item['input_hashes'].items(): assert sha(path) == digest, path
    native = read(HERE / 'runtime/owner_sources/before_extension.json')
    before = native[str(ROOT / 'agent/backtest/engines/us_cash_account.py')]
    assert sha(before['archive']) == before['sha256']
    previous_manifest = read(source / 'runtime/accounts_v1/batch_manifest.json')
    assert previous_manifest['source_hashes'][str(ROOT / 'agent/backtest/engines/us_cash_account.py')] == before['sha256']
    receipts = read(HERE / 'sources.json')
    for row in receipts:
        if row.get('path'): assert sha(row['path']) == row['sha256']
    def index_row(cik):
        row, = [r for r in receipts if r.get('cik') == cik]
        match, = row['matching_filing']; return match
    ctlt_index, ea_index = index_row('1596783'), index_row('712515')
    html = (HERE / 'runtime/sources_v1/ctlt_completion.html').read_text()
    published = re.search(r'datePublished":"([^"]+)"', html).group(1)
    assert published == '2024-12-18T09:00:41.000Z'
    assert ctlt_index['acceptanceDateTime'] == '2024-12-18T14:49:29.000Z'
    assert ea_index['acceptanceDateTime'] == '2026-08-04T20:21:36.000Z'
    contracts = {}
    for symbol, legal, processing, last, price, available, url, model in [
        ('CTLT.US', '2024-12-18', '2024-12-18', '2024-12-17', 63.5,
         pd.Timestamp(published)+pd.Timedelta(hours=1),
         'https://www.sec.gov/Archives/edgar/data/1596783/000119312524280922/d902883d8k.htm',
         'current issuer datePublished+1h scenario; historical dissemination not certified'),
        ('EA.US', '2026-08-04', '2026-08-05', '2026-08-04', 210.,
         pd.Timestamp(ea_index['acceptanceDateTime'])+pd.Timedelta(hours=1),
         'https://www.sec.gov/Archives/edgar/data/712515/000114036126031157/ef20079099_8k.htm',
         'SEC acceptance+1h research availability; not a broker receipt')]:
        contracts[symbol] = {'us_known_cash_merger_contract': True, 'legal_date': legal, 'date': processing,
            'last_trade_date': last, 'amount': price, 'pay_date': None, 'payment_status': 'unconfirmed',
            'cash_currency': 'USD', 'cash_entitlement_id': symbol+'-'+legal+'-cash',
            'completion_confirmed': True, 'source': url, 'completion_source': url, 'cash_amount_source': url,
            'completion_available_at': available.isoformat(), 'availability_model': model,
            'availability_source': 'https://www.catalent.com/news/novo-holdings-completes-acquisition-of-catalent' if symbol == 'CTLT.US' else url}
    save(HERE / 'known_cash_contracts.json', contracts)
    config = read(item['base_config'])
    for symbol, contract in contracts.items():
        matches = [e for e in config['us_corporate_actions'] if e['symbol'] == symbol and e['kind'] == 'merger']
        original, = matches; assert original['date'] == contract['date'] and original['amount'] == contract['amount']
    strict = dict(contracts['CTLT.US'], completion_available_at=(pd.Timestamp(ctlt_index['acceptanceDateTime'])+pd.Timedelta(hours=1)).isoformat())
    strict_config = deepcopy(config); strict_config['us_corporate_actions'] = [{'symbol': 'CTLT.US', 'kind': 'merger', **strict}]
    try: GlobalEquityEngine(strict_config, market='us')
    except ValueError as exc:
        assert 'earlier session-open order' in str(exc); strict_rejection = str(exc)
    else: raise AssertionError('SEC-only CTLT late clock was incorrectly admitted at the opening')
    # Complete shadow construction checks every enabled event before accounts.
    check = deepcopy(config); check['us_corporate_actions'] = [dict(e, **contracts[e['symbol']]) if e['symbol'] in contracts and e['kind']=='merger' else e for e in config['us_corporate_actions']]
    GlobalEquityEngine(check, market='us')
    sources = []
    for source_row in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
        frame = pd.read_csv(source_row['path'], index_col=0, parse_dates=True)
        for policy, original in [('legacy_day3','day3'), ('known_day3','day3'), ('legacy_defensive2','defensive2'), ('known_defensive2','defensive2')]:
            frame['score_monthly_'+policy] = frame['score_monthly_'+original]
            np.testing.assert_array_equal(frame['score_monthly_'+policy], frame['score_monthly_'+original])
        path = out / 'inputs' / (source_row['symbol']+'.csv'); path.parent.mkdir(exist_ok=True); frame.to_csv(path,index_label='date')
        sources.append({**source_row, 'path': str(path), 'columns': {**source_row['columns'], **{'score_monthly_'+p:'score_monthly_'+p for p in ['legacy_day3','known_day3','legacy_defensive2','known_defensive2']}}})
    bridge = out/'data_bridge.yaml'; bridge.write_text(yaml.safe_dump({'sources': sources}))
    save(out/'base_config.json', config)
    item.update(bridge=str(bridge), bridge_sha256=sha(bridge), base_config=str(out/'base_config.json'), base_config_sha256=sha(out/'base_config.json'), input_hashes={r['path']:sha(r['path']) for r in sources})
    owners = [HERE/'protocol.json', HERE/'signal_engine.py', HERE/'audit_cash.py', HERE/'target_audit.py', Path(__file__), HERE/'known_cash_contracts.json',
        ROOT/'agent/backtest/engines/known_cash_merger.py', ROOT/'agent/backtest/engines/us_cash_account.py']
    hashes = {str(p):sha(p) for p in owners}
    hashes.update({r['path']:r['sha256'] for r in receipts if r.get('path')})
    hashes.update(old['markets']['US']['input_hashes'])
    save(out/'protocol.json',read(HERE/'protocol.json'))
    save(out/'prepared.json', {'protocol_sha256':sha(HERE/'protocol.json'), 'source_and_input_hashes':hashes, 'markets':{'US':item}})
    (out/'factor_receipts.json').hardlink_to(source/'runtime/inputs_v1/factor_receipts.json')
    save(HERE/'source_review.json', {'cash_terms':{'CTLT.US':63.5,'EA.US':210.},'completed_acquisitions_verified':True,
        'CTLT_publisher_current_timestamp':published, 'CTLT_SEC_acceptance':ctlt_index['acceptanceDateTime'],
        'strict_SEC_only_open_rejected':strict_rejection, 'publisher_clock_is_conditional':True,
        'known_amounts_do_not_prove_broker_receipts':True, 'new_factor_analysis_calls':0, 'same_scores':True, 'new_accounts_planned':16})
    print('PREPARED16 accounting replays; CTLT SEC-only opening clock correctly rejected',flush=True)


if __name__ == '__main__': main()
