"""Replay native observer on real funded closing snapshots, without account PnL."""
import copy
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import yaml

from backtest.engines.equity_profit_guard import EquityProfitGuardMixin
from freeze import HERE, read, save, sha

FIELDS = ['entry_time','pending','month','anchor','raw_reference_close','split_ratio',
          'reference_close','stop_level','observed_date']


def replay(observations, previous, data, events, day):
    owner = object.__new__(EquityProfitGuardMixin)
    owner.positions = {r['symbol']: SimpleNamespace(direction=1, leverage=1,
        entry_time=pd.Timestamp(r['entry_time']), size=r['quantity']) for r in observations}
    owner._cash_events = copy.deepcopy(events)
    owner._profit_guard_state = {s: {k:r[k] for k in FIELDS} for s,r in previous.items()}
    owner._profit_guard_journal = []
    owner._observe_monthly_price_stop(pd.Timestamp(day), data, False)
    assert owner._profit_guard_journal == observations
    return owner._profit_guard_journal


def main():
    assert not (HERE / 'native_prefix_verification.json').exists()
    # Closing quantities/entry identities must already reconcile to actual
    # native fills before being used as these observer-only snapshots.
    audit = read(HERE / 'independent_verification.json'); results = []
    for account in audit['accounts']:
        if not account['complete'] or account['policy'] != 'stop':
            continue
        run = Path(account['run_dir']); cfg = read(run / 'config.json')
        rows = [r for r in read(run / 'artifacts/profit_guard.json') if r['event']=='observe']
        days = sorted({r['date'] for r in rows})
        sources = yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources']
        data = {s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True,float_precision='round_trip') for s in sources}
        for day in [days[0],days[len(days)//2],days[-1]]:
            current = [r for r in rows if r['date']==day]; previous = {}
            for r in rows:
                if r['date'] < day:
                    previous[r['symbol']] = r
            originals = replay(current,previous,data,cfg['us_corporate_actions'],day)
            changed = {s:f.copy() for s,f in data.items()}
            for f in changed.values():
                future=f.index>pd.Timestamp(day)
                f.loc[future,['open','high','low','close']] *= 11
                f.loc[future,'volume'] *= 13
            later_events = copy.deepcopy(cfg['us_corporate_actions']) + [dict(symbol=current[0]['symbol'],
                kind='unsupported',date='2030-01-02',reason='adversarial future event')]
            assert replay(current,previous,changed,later_events,day)==originals
            prefix = {s:f.loc[:day].copy() for s,f in data.items()}
            past_events = [e for e in cfg['us_corporate_actions'] if e['date']<=day]
            assert replay(current,previous,prefix,past_events,day)==originals
            results.append(dict(account=account['key'],day=day,actual_funded_positions=len(current),
                real_native_observer_exact=True, actual_future_prices_and_events_perturbed=True,
                actual_source_prefix_truncated=True))
    save(HERE / 'native_prefix_verification.json',dict(checkpoints=results,
         actual_complete_stop_accounts=sum(a['complete'] and a['policy']=='stop' for a in audit['accounts']),
         scope='Three actual funded closing snapshots/account;native close observer only,not new account backtests or universal path proof',
         financial_rule_changes=False, new_accounts=0, new_benches=0, goal_complete=False))
    print('NATIVE_OBSERVER_PREFIX_VERIFIED',len(results),flush=True)


if __name__=='__main__':
    main()
