"""Make a new prepared revision for the one unresolved CTRA action."""
import csv
from datetime import datetime, timedelta
from pathlib import Path

from common import HERE, ROOT, read, save, sha
from backtest.engines.global_equity import GlobalEquityEngine


def main():
    old = HERE/'runtime/inputs_v3'
    out = HERE/'runtime/inputs_v4'
    prepared = read(old/'prepared.json')
    market = prepared['markets']['US']
    assert sha(old/'protocol.json') == prepared['protocol_sha256'] == sha(HERE/'protocol.json')
    assert sha(market['base_config']) == market['base_config_sha256']
    assert sha(market['bridge']) == market['bridge_sha256']
    cfg = read(market['base_config'])
    refs = read(HERE/'ctra_sources.json')
    deps = prepared['source_and_input_hashes']
    for name in ('completion_8k','agreement','issuer_wire','index'):
        row = refs[name]
        assert sha(row['path']) == row['sha256']
        deps[row['path']] = row['sha256']
        if name != 'index':
            assert row['status'] == 200 and Path(row['path']).stat().st_size == row['bytes']
    wire = Path(refs['issuer_wire']['path']).read_text()
    agreement = Path(refs['agreement']['path']).with_suffix('.txt').read_text()
    completion = Path(refs['completion_8k']['path']).with_suffix('.txt').read_text()
    assert all(t in agreement for t in ('0.70 fully paid','No fractional shares','then-prevailing prices'))
    assert all(t in completion for t in ('0.70 fully paid','No fractional shares','May 7, 2026'))
    assert '2026-05-07T12:30:00Z' in wire and 'May 07, 2026 08:30 ET' in wire
    idx = refs['filing_index_rows']['0001104659-26-057278']
    assert idx['form']=='8-K' and idx['primaryDocument'] in refs['completion_8k']['url']
    published = datetime.fromisoformat('2026-05-07T12:30:00+00:00')
    def clocks(when):
        return dict(completion_published_at=when.isoformat(),
                    completion_available_at=(when+timedelta(hours=1)).isoformat())
    target = [e for e in cfg['us_corporate_actions'] if e['symbol']=='CTRA.US' and e['kind']=='unsupported']
    (previous,) = target
    assert previous['date'] == previous['legal_date'] == '2026-05-07' and previous['reason']=='STOCK_MERGER'
    action = dict(symbol='CTRA.US', child='DVN.US', kind='merger', date='2026-05-07', legal_date='2026-05-07',
                  last_trade_date='2026-05-06', ratio=.7, stock_ratio_numerator=7, stock_ratio_denominator=10,
                  amount=0., us_stock_merger_cil_contract=True, cash_entitlement_id='CTRA.US-2026-05-07-agent-CIL',
                  cash_currency='USD', pay_date=None, payment_status='unconfirmed', fractional_proceeds_known=False,
                  actual_cash_amount=None, cash_fraction_policy='agent_sale_unknown_unpaid', completion_confirmed=True,
                  availability_source=refs['issuer_wire']['url'],
                  availability_model='Issuer wire published 08:30 ET plus one hour; archived page, historical vintage unverified',
                  source=refs['completion_8k']['url'], completion_source=refs['completion_8k']['url'],
                  stock_entitlement_source=refs['agreement']['url'], cash_fraction_source=refs['agreement']['url'],
                  stock_delivery_model='effective_session_then_native_liquidation', broker_delivery_certified=False,
                  **clocks(published))
    quotes = {}
    for symbol in ('CTRA.US','DVN.US'):
        path = old/'quotes'/f'{symbol}.csv'
        assert sha(path) == market['input_hashes'][str(path)]
        with path.open() as file:
            rows = list(csv.DictReader(file))
        quotes[symbol] = {}
        fields = ('open','high','low','close','volume')
        for row in rows:
            day = row['date']
            if not '2026-05-06' <= day <= '2026-05-08':
                continue
            if all(not row[k] for k in fields):
                assert symbol=='CTRA.US' and day>'2026-05-06'
                continue
            assert all(row[k] for k in fields) and day not in quotes[symbol]
            quotes[symbol][day] = {k:float(row[k]) for k in fields}
    assert set(quotes['CTRA.US']) == {'2026-05-06'}
    assert set(quotes['DVN.US']) == {'2026-05-06','2026-05-07','2026-05-08'}
    for symbol in quotes:
        for row in quotes[symbol].values():
            assert 0 < row['low'] <= min(row['open'],row['close']) <= max(row['open'],row['close']) <= row['high']
            assert row['volume'] > 0

    pos = cfg['us_corporate_actions'].index(previous)
    cfg['us_corporate_actions'][pos] = {**action, **clocks(datetime.fromisoformat(idx['acceptanceDateTime'].replace('Z','+00:00')))}
    try:
        GlobalEquityEngine(cfg, market='us')
    except ValueError as exc:
        assert str(exc) == 'Stock merger completion is not available by the processing open', exc
        rejected = dict(event=cfg['us_corporate_actions'][pos], reason=str(exc))
    else:
        raise AssertionError('After-open SEC acceptance was incorrectly allowed')
    cfg['us_corporate_actions'][pos] = action
    GlobalEquityEngine(cfg, market='us')
    archive = HERE/'runtime/owner_sources/before_cil/manifest.json'
    changed = {}
    preimages = read(archive)
    for path, digest in list(deps.items()):
        actual = sha(path)
        if actual != digest:
            row = preimages[path]
            assert sha(row['path']) == row['sha256'] == digest
            changed[path] = dict(before=digest, archived=row['path'], after=actual)
            deps[row['path']] = digest
            deps[path] = actual
    assert set(changed) == {str(ROOT/'agent/backtest/engines/us_cash_account.py'),
                            str(ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md')}
    out.mkdir()
    for name in ('protocol.json','factor_receipts.json'):
        (out/name).write_bytes((old/name).read_bytes())
    save(out/'base_config.json',cfg)
    save(out/'action_amendment.json',dict(previous=previous, updated=action, source_rows=refs,
         rejected_completion_clock=rejected, quote_checks=quotes, changed_native_sources=changed,
         original_prepared_sha256=sha(old/'prepared.json'), prior_batch='accounts_v1',
         untouched_signal_and_quote_files=True, untouched_economic_and_predictive_gates=True,
         observed_agent_proceeds=False, observed_agent_payment=False, observed_broker_delivery=False))
    market.update(base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'))
    for path in (archive, HERE/'ctra_sources.json', Path(__file__), out/'action_amendment.json',
                 out/'factor_receipts.json', ROOT/'agent/backtest/engines/stock_merger_cil.py'):
        deps[str(path)] = sha(path)
    save(out/'prepared.json',prepared)
    print('STAGED', out, 'one event amended; former source bytes archived')


if __name__ == '__main__':
    main()
