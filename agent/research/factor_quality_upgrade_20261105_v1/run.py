"""One frozen score experiment in six isolated native historical accounts."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import json
import shutil

import pandas as pd

from . import conservative_profitability as factor
from ..us_factor_promotion_20261104 import historical_execution as h
from ..us_factor_promotion_20261104.historical_merger_ledger import MergerLedger
from ..cross_market_promotion_20261104.paper_store import immutable_json

HERE = Path(__file__).resolve().parent
OLD = h.HERE / 'historical_execution_20261105_v1'
NAMES = ('conservative_profitability', 'original_negaccr', 'matched_gross_equal_weight')
D = h.D


def candidate_decision(original, policy):
    states = deepcopy(original['states'])
    index = pd.DatetimeIndex([pd.Timestamp(original['asof'])])
    symbols = list(states)
    panels = {key: pd.DataFrame(float('nan'), index=index, columns=symbols)
              for key in ('fund:cfo', 'fund:net_income', 'fund:total_assets')}
    available = pd.DataFrame({s: pd.Series(pd.NaT, index=index, dtype='datetime64[ns, UTC]') for s in symbols})
    for s, state in states.items():
        f = state['fundamental']
        if f['status'] != 'AVAILABLE':
            continue
        values = f['facts_usd']
        for key, field in [('fund:cfo', 'cfo'), ('fund:net_income', 'income'), ('fund:total_assets', 'assets')]:
            panels[key].loc[index[0], s] = float(values[field])
        available.loc[index[0], s] = max(pd.Timestamp(f['filing_available_at_utc']), pd.Timestamp(state['source_known_at_utc']))
        f['original_negaccr_score'] = f['score']
        f['score'] = str(min(D(values['cfo']), D(values['income'])) / D(values['assets']))
    actual = factor.compute(panels | {'available_at': available}).iloc[0]
    for s, state in states.items():
        f = state['fundamental']
        if f['status'] != 'AVAILABLE':
            if pd.notna(actual[s]):
                raise ValueError('Candidate filled an unknown')
        else:
            if pd.isna(actual[s]) or abs(D(str(actual[s]))-D(f['score'])) > D('1e-12'):
                raise ValueError('Candidate vector/Decimal mismatch')
            f['core_score'] = str(actual[s])
    allocation = h.signal.portfolio(policy['members'], states, policy['portfolio'])
    if sum(map(D, allocation['reference_weights'].values())) != sum(map(D, original['candidate']['reference_weights'].values())):
        raise ValueError('Score substitution changed the target gross')
    return {'states': states, 'allocation': allocation}


def summarize(name, cost, ledger, curve, audit):
    snapshot = ledger.snapshot()
    initial = ledger.policy['initial_cash']
    annual = {}; start = D(initial)
    for year in ('2023', '2024', '2025', '2026'):
        rows = [r for r in curve if r['date'].startswith(year)]
        annual[year] = str(D(rows[-1]['nav']) / start - 1)
        start = D(rows[-1]['nav'])
    contribution = {s: D(0) for s in ledger.positions}
    for fill in ledger.fills:
        order = snapshot['orders'][fill['order_id']]['request']
        sign = 1 if order['side'] == 'sell' else -1
        contribution[order['symbol']] += sign * D(fill['quantity'])*D(fill['price']) - D(fill['fee'])
    for s, q in ledger.positions.items():
        if q:
            contribution[s] += q*ledger.marks[s]
    for claim in ledger.receivables.values():
        # Sale proceeds are already included in the trade cash flow.
        if claim['kind'] == 'cash_merger_gross':
            contribution[claim['symbol']] += claim['amount']
    if abs(sum(contribution.values()) - (ledger.equity()-D(initial))) > D('1e-20'):
        raise ValueError('Stock contribution does not reconcile to whole-account PnL')
    positives = sum((max(v,D(0)) for v in contribution.values()), D(0))
    return {
        'strategy': name, 'cost': cost, 'net_nav': h.metrics([r['nav'] for r in curve], initial),
        'nav_less_exit_fee': h.metrics([r['nav_less_exit_fee_reserve'] for r in curve], initial),
        'annual_returns': annual,
        'average_actual_gross': str(sum((D(r['gross_exposure']) for r in curve),D(0))/len(curve)),
        'peak_actual_gross': str(max(D(r['gross_exposure']) for r in curve)),
        'merger_claim_full_haircut_fixed_trades': h.metrics([
            str(D(r['nav'])-D(r['receivables']['cash_merger_gross'])) for r in curve], initial),
        'net_contribution_by_symbol': {s: str(v) for s,v in contribution.items()},
        'largest_positive_contribution_share': str(max(contribution.values())/positives) if positives else None,
        'fees': audit['total_fees'], 'slippage': audit['modeled_slippage_usd'],
        'orders': len(snapshot['orders']), 'fills': len(snapshot['fills']),
        'canceled_orders': sum(o['status']=='canceled' for o in snapshot['orders'].values()),
        'end_cash': snapshot['cash'], 'end_receivables': snapshot['receivables'],
        'orders_enabled': False, 'production_eligible': False, 'independent_oos_verified': False,
    }


def run():
    protocol = h.read(HERE/'protocol.json')
    for path, expected in protocol['sources'].items():
        if h.sha(path) != expected:
            raise ValueError('Registered input changed: '+path)
    out = HERE/'results'; out.mkdir(exist_ok=False)
    try:
        code = sorted(HERE.glob('*.py'))
        record = {'started_at_utc': datetime.now(timezone.utc).isoformat(),
                  'protocol_sha256': h.sha(HERE/'protocol.json'),
                  'code': {str(p): h.sha(p) for p in code},
                  'evidence_type': h.EVIDENCE, 'orders_enabled': False}
        immutable_json(out/'implementation_seal.json', record)
        (out/'code').mkdir()
        for p in code:
            shutil.copyfile(p,out/'code'/p.name)
        policy = h.read(h.HERE/'policy.json')
        annual, facts, prices, receipts, contract = h.load_inputs(policy)
        registration = h.read(h.CROSS/'validation_policy_v1.json')
        account = next(a for a in registration['accounts'] if a['market']=='US')
        old_decisions = h.read(OLD/'decisions.json')
        decisions = {}; diagnostic = {n: Counter() for n in NAMES[:2]}
        for day, old in old_decisions.items():
            recomputed = h.decision(policy,annual,facts,receipts,day,contract)
            if recomputed != old:
                raise ValueError('Existing causal extraction no longer reproduces saved decision: '+day)
            new = candidate_decision(old,policy)
            weights = {NAMES[0]: new['allocation']['reference_weights'],
                       NAMES[1]: old['candidate']['reference_weights'], NAMES[2]: old['control_weights']}
            decisions[day] = {'original': old, 'new': new, 'weights': weights}
            for name, selected in [(NAMES[0],new['allocation']['selected']), (NAMES[1],old['candidate']['selected'])]:
                for s in selected:
                    f = old['states'][s]['fundamental']['facts_usd']
                    diagnostic[name]['selected_slots'] += 1
                    diagnostic[name]['negative_income_slots'] += D(f['income']) < 0
                    diagnostic[name]['negative_cfo_slots'] += D(f['cfo']) < 0
        immutable_json(out/'decisions.json', decisions)
        immutable_json(out/'score_diagnostic.json',diagnostic)
        cal = h.calendar(); dates = cal.loc[h.FIRST:h.LAST].index
        h.planner.schedule, h.planner.settlement = h.schedule, h.settlement
        (out/'sources').mkdir(); bundles = {}
        for date in dates:
            day = str(date.date()); prior = str(cal.index[cal.index.get_loc(date)-1].date())
            bundle = {'day':day,'market':'US','known_at':(cal.loc[date,'close']+pd.Timedelta(minutes=5)).isoformat(),
                      'actual_generated_at':record['started_at_utc'],'evidence_type':h.EVIDENCE,
                      'historical_recording_clock_is_simulated':True,
                      'bars':{s:{d:rows[d] for d in (prior,day) if d in rows} for s,rows in prices.items()},
                      'actions':{s:[] for s in prices},'forecast_sealed':False,'monthend':day in decisions,
                      'decision':decisions.get(day)}
            path = out/'sources'/(day+'.json'); immutable_json(path,bundle)
            bundles[day] = {**bundle,'path':str(path),'source_sha256':h.sha(path)}
        summaries = []
        for cost, fees in protocol['cost_scenarios'].items():
            for name in NAMES:
                label = cost+'__'+name; folder = out/label; folder.mkdir()
                acct = {**account,**fees,'id':label,'created_at':bundles[h.FIRST]['known_at'],
                        'candidate':factor.__alpha_meta__['id'] if name==NAMES[0] else name,
                        'mode':'research_validation_paper','orders_enabled':False,
                        'max_target_gross':registration['max_target_gross'],'economic_admission':'NOT_PROMOTED',
                        'evidence_type':h.EVIDENCE,'actual_generated_at':record['started_at_utc'],
                        'cash_merger_contract':contract,'adapter_sha256':h.sha(h.HERE/'historical_merger_ledger.py'),
                        'historical_recording_clock_is_simulated':True}
                ledger = MergerLedger(acct)
                def seal(day):
                    bundle = bundles[day]; date = pd.Timestamp(day)
                    next_day = cal.index[cal.index.get_loc(date)+1]
                    known = (pd.Timestamp(bundle['known_at'])+pd.Timedelta(minutes=1)).isoformat()
                    ledger.apply({'id':label+':target:'+day,'kind':'target','known_at':known,
                        'signal_at':cal.loc[date,'close'].isoformat(),'decision_session':day,
                        'execute_at':cal.loc[next_day,'open'].isoformat(),'expires_at':cal.loc[next_day,'close'].isoformat(),
                        'weights':decisions[day]['weights'][name],
                        'marks':{s:prices[s].get(day,{}).get('close') for s in prices},
                        'rules':{s:{'known_at':known,'valid_from':known,
                            'valid_until':(cal.loc[next_day,'close']+pd.Timedelta(seconds=1)).isoformat(),
                            'step':'1','min_qty':'1','min_notional':'0','historical_rule_certified':False,
                            'rule_meaning':'DECLARED_WHOLE_SHARE_MODEL'} for s in prices},
                        'source_path':bundle['path'],'source_sha256':bundle['source_sha256'],
                        'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True})
                seal(h.FIRST); curve=[]
                for date in dates[1:]:
                    day=str(date.date()); bundle=bundles[day]
                    if day==contract['recognized_at'][:10]:
                        ledger.apply({'id':label+':EXAS:cash-merger','kind':'cash_merger_entitlement',
                            'symbol':'EXAS','known_at':contract['recognized_at'],'recognized_at':contract['recognized_at'],
                            'eligible_quantity':str(ledger.positions['EXAS']),'gross_per_share':contract['gross_per_share'],
                            'source_sha256':contract['completion_source_sha256'],'source_path':contract['completion_source_path'],
                            'evidence_type':h.EVIDENCE,'historical_recording_clock_is_simulated':True})
                    events,_=h.planner.build_plan(ledger,bundle,acct,bundle['known_at'],allow_targets=False)
                    for event in events:
                        event.update(evidence_type=h.EVIDENCE,historical_recording_clock_is_simulated=True)
                        ledger.apply(event)
                    curve.append(h.detail(ledger,day))
                    if day in decisions: seal(day)
                snapshot=ledger.snapshot()
                audit=h.audit_prices_and_chain(acct,ledger.events,snapshot,curve,prices)
                summary=summarize(name,cost,ledger,curve,audit)
                immutable_json(folder/'events_and_snapshot.json',{'events':ledger.events,'snapshot':snapshot})
                immutable_json(folder/'daily_curve.json',curve)
                immutable_json(folder/'audit.json',audit)
                immutable_json(folder/'summary.json',summary)
                summaries.append(summary)
                print(json.dumps({'complete':label,'net_nav':summary['net_nav'],'fills':summary['fills']}),flush=True)
        for p,expected in protocol['sources'].items():
            if h.sha(p)!=expected: raise ValueError('Input changed during experiment: '+p)
        for p,expected in record['code'].items():
            if h.sha(p)!=expected: raise ValueError('Implementation changed during experiment: '+p)
        immutable_json(out/'summary.json',{'accounts':summaries,'completed_at_utc':datetime.now(timezone.utc).isoformat(),
            'evidence_type':h.EVIDENCE,'independent_oos_verified':False,'orders_enabled':False})
    except Exception as error:
        immutable_json(out/'failure.json',{'error':f'{type(error).__name__}: {error}',
            'failed_at_utc':datetime.now(timezone.utc).isoformat(),'orders_enabled':False})
        raise


if __name__=='__main__':
    run()
