"""Run the fixed ARK10 rules as an isolated, explicitly retrospective scenario.

No network, broker, current-account mutation, automatic admission, or parameter
selection. Full source window is retained, including the acquired EXAS gap.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import shutil

import exchange_calendars as xcals
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from . import signal
from .historical_merger_ledger import MergerLedger
from .historical_execution_audit import reconstruct
from ..cross_market_promotion_20261104 import validation_accounts as planner
from ..cross_market_promotion_20261104.market_inputs import valid_bar
from ..cross_market_promotion_20261104.paper_ledger import D, digest, NATIVE
from ..cross_market_promotion_20261104.paper_store import immutable_json

HERE = Path(__file__).resolve().parent
CROSS = HERE.parent / 'cross_market_promotion_20261104'
TRADING = Path('/Users/chrise/GitHub/TradingAgents')
DATA = TRADING / 'data/research/equity_pit_20261026_v001'
GAP = HERE / 'historical_gap_20261105_v1'
LIFECYCLE = TRADING / 'docs/research/equities_exas_lifecycle_20261027'
EVIDENCE = 'RETROSPECTIVE_EXECUTION_SCENARIO_NOT_FORWARD_OR_UNSEEN_OOS'
FIRST, LAST = '2022-12-30', '2026-09-30'
STRATEGIES = ('negaccr_equal_weight', 'matched_target_gross_equal_weight')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


@lru_cache(maxsize=1)
def calendar():
    if xcals.__version__ != '4.13.2':
        raise ValueError('Unreviewed exchange calendar version')
    return xcals.get_calendar('XNYS', start='2022-01-01', end='2028-01-01').schedule


def schedule(market, start, end):
    if market != 'US':
        raise ValueError('US-only historical adapter')
    return calendar().loc[start:end].loc[lambda f: f.index < pd.Timestamp(end)]


@lru_cache(maxsize=None)
def settlement(market, day):
    cal = schedule(market, day, str((pd.Timestamp(day) + pd.Timedelta(days=20)).date()))
    dates = cal.index[cal.index > pd.Timestamp(day)]
    holidays = USFederalHolidayCalendar().holidays(start=day, end=dates[-1])
    dates = dates.difference(holidays)
    lag = 2 if day < '2024-05-28' else 1
    return cal.loc[dates[lag - 1], 'close'].isoformat()


def price_rows(path):
    with Path(path).open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    result = {}
    for row in rows:
        day = row['date'][:10]
        if day in result or not valid_bar(row):
            raise ValueError('Duplicate or invalid source bar: ' + str(path) + ':' + day)
        if D(row.get('dividend', 0)) or D(row.get('split', 0)):
            raise ValueError('This scenario requires explicit handling of additional reported actions')
        result[day] = {key: row[key] for key in ('open', 'high', 'low', 'close', 'volume')}
    return result


def source_paths(policy):
    paths = [Path(__file__), HERE/'historical_merger_ledger.py', HERE/'historical_execution_audit.py',
             HERE/'signal.py', HERE/'policy.json', CROSS/'validation_policy_v1.json',
             CROSS/'paper_ledger.py', CROSS/'paper_store.py', CROSS/'validation_accounts.py',
             CROSS/'market_inputs.py', CROSS/'independent_audit.py', NATIVE,
             Path(signal.negaccr.__file__), Path(signal.research_portfolio_weights.__file__),
             DATA/'identities.json', DATA/'filings.json', DATA/'source-receipts.json',
             DATA/'prices/US_sessions.csv', GAP/'reconciliation.json', GAP/'verification.json',
             GAP/'derived/EXAS_candidate_joined.csv', LIFECYCLE/'lifecycle-evidence.json',
             LIFECYCLE/'registration.json']
    for member in policy['members']:
        p = DATA/'raw'/('CIK'+member['cik']+'-facts.json')
        paths += [p, Path(str(p)+'.receipt.json')]
        if member['symbol'] != 'EXAS':
            paths.append(DATA/'prices'/(member['symbol']+'.US.csv'))
    life = read(LIFECYCLE/'lifecycle-evidence.json')
    paths += [TRADING/filing['parent_file'] for filing in life['filings']]
    return list(dict.fromkeys(paths))


def load_inputs(policy):
    if sha(DATA/'identities.json') != policy['universe_source_sha256']:
        raise ValueError('Frozen cohort identity changed')
    identities = read(DATA/'identities.json')
    if {(r['symbol'].removesuffix('.US'), r['cik']) for r in identities} != {(r['symbol'],r['cik']) for r in policy['members']}:
        raise ValueError('Historical cohort differs from frozen policy')
    if sha(GAP/'derived/EXAS_candidate_joined.csv') != 'a8e7dd71e87641482b8946d4554d0ede5634fd0b40cf0abd5e93f57d3eb1a6e6':
        raise ValueError('EXAS candidate differs from reconciled 807-session package')
    filings = read(DATA/'filings.json')
    annual, facts, prices, receipts = {}, {}, {}, {}
    columns = ['form', 'reportDate', 'acceptanceDateTime', 'accessionNumber', 'primaryDocument']
    for member in policy['members']:
        s, cik = member['symbol'], member['cik']
        records = [row for row in filings if row['cik'] == cik and row['form'] in ('10-K','10-K/A')]
        annual[s] = {'cik':cik, 'filings':{'recent':{key:[row[key] for row in records] for key in columns}}}
        path = DATA/'raw'/('CIK'+cik+'-facts.json')
        receipt = read(str(path)+'.receipt.json')
        if receipt['status'] != 200 or receipt['sha256'] != sha(path):
            raise ValueError('Unverified saved SEC companyfacts capture')
        facts[s], receipts[s] = read(path), receipt
        prices[s] = price_rows(GAP/'derived/EXAS_candidate_joined.csv' if s=='EXAS' else DATA/'prices'/(s+'.US.csv'))
        last = '2026-03-20' if s == 'EXAS' else LAST
        expected = {str(d.date()) for d in calendar().loc[FIRST:last].index}
        if set(prices[s]) != expected:
            raise ValueError('Full source-window session coverage mismatch: '+s)
    life = read(LIFECYCLE/'lifecycle-evidence.json')
    for filing in life['filings']:
        if sha(TRADING/filing['parent_file']) != filing['parent_sha256']:
            raise ValueError('Original SEC lifecycle source changed')
    completion = next(f for f in life['filings'] if f['accession'] == '0001193125-26-118700')
    if life['cash_right']['gross_usd_per_eligible_share'] != 105 or life['broker_cash_spendable_at'] is not None:
        raise ValueError('Merger assumptions need a new review')
    contract = {'symbol':'EXAS', 'cik':'0001124140', 'gross_per_share':'105',
                'recognized_at':completion['research_available_at_utc'],
                'accepted_at':completion['accepted_at_utc'],
                'completion_source_path':str(TRADING/completion['parent_file']),
                'completion_source_sha256':completion['parent_sha256'],
                'cash_payment_assumption':'NO_PAYMENT_IMPUTED; gross claim remains nonspendable through endpoint',
                'withholding_and_broker_fees':None, 'exact_legal_effective_clock':None}
    return annual, facts, prices, receipts, contract


def decision(policy, annual, facts, receipts, day, contract):
    asof = (calendar().loc[day,'close'] + pd.Timedelta(minutes=5)).to_pydatetime()
    states = {}
    for member in policy['members']:
        s = member['symbol']
        fundamental = signal.annual_signal(facts[s], annual[s], asof, policy['formula'])
        states[s] = {'fundamental':fundamental,
                     'eligible_for_reference_weights':s!='EXAS' or day < contract['recognized_at'][:10],
                     'source_known_at_utc':asof.isoformat(), 'source_known_clock_is_simulated':True,
                     'actual_companyfacts_captured_at':receipts[s]['captured_at_utc']}
    check = signal.bind_workspace_factor(states, asof)
    allocation = signal.portfolio(policy['members'], states, policy['portfolio'])
    gross = sum(map(D, allocation['reference_weights'].values()))
    usable = [s for s, state in states.items() if state['eligible_for_reference_weights']]
    each = (gross / len(usable)).quantize(D('1e-18'), rounding=ROUND_FLOOR)
    control = {s:str(each if s in usable else D(0)) for s in states}
    return {'asof':asof.isoformat(), 'states':states, 'core_factor_check':check,
            'candidate':allocation, 'control_weights':control,
            'historical_recording_clock_is_simulated':True,
            'manual_Nov2026_TSLA_amendment_exception_applied':False}


def metrics(values, initial):
    high, worst = D(initial), D(0)
    for value in values:
        high = max(high, D(value))
        worst = max(worst, (high-D(value))/high)
    return {'return':str(D(values[-1])/D(initial)-1), 'max_close_drawdown':str(worst),
            'end_value':str(values[-1]), 'sessions':len(values)}


def detail(ledger, day):
    nav = ledger.equity()
    held = sum((q * ledger.marks[s] for s,q in ledger.positions.items() if q), D(0))
    reserve = sum((max(D(ledger.policy['minimum_fee']), q*ledger.marks[s]*D(ledger.policy['fee_bps'])/10000)
                   for s,q in ledger.positions.items() if q), D(0))
    claims = {kind:str(sum((r['amount'] for r in ledger.receivables.values() if r['kind']==kind),D(0)))
              for kind in ('sale','dividend','cash_merger_gross')}
    return {'date':day, 'cash':str(ledger.cash), 'nav':str(nav),
            'market_value':str(held), 'positions':{s:str(q) for s,q in ledger.positions.items()},
            'receivables':claims, 'exit_fee_reserve':str(reserve),
            'nav_less_exit_fee_reserve':str(nav-reserve), 'gross_exposure':str(held/nav)}


def audit_prices_and_chain(policy, events, snapshot, curve, prices):
    financial = reconstruct(policy, events, snapshot)
    previous = digest({'policy':policy, 'native_sha256':sha(NATIVE)})
    slippage, checked = D(0), 0
    for event in events:
        previous = digest({'previous':previous, 'event':digest(event)})
        if event['kind'] == 'fill':
            order = snapshot['orders'][event['order_id']]['request']
            s, day = order['symbol'], event['execution_at'][:10]
            raw = D(prices[s][day]['open'])
            adjustment = D(policy['slippage_bps'])/10000
            expected = raw*(1 + (1 if order['side']=='buy' else -1)*adjustment)
            prevday = str(calendar().index[calendar().index.get_loc(pd.Timestamp(day))-1].date())
            capacity = (D(prices[s][prevday]['volume'])/1000).to_integral_value(rounding=ROUND_FLOOR)
            if D(event['price']) != expected or D(event['reference_open']) != raw or D(event['observed_capacity']) != capacity:
                raise ValueError('Fill source/open/capacity mismatch')
            # Independently index valid settlement dates, without the adapter helper.
            dates = calendar().index[calendar().index > pd.Timestamp(day)][:20]
            bank_holidays = set(USFederalHolidayCalendar().holidays(start=day,end=dates[-1]))
            valid = [d for d in dates if d not in bank_holidays]
            lag = 2 if pd.Timestamp(day) < pd.Timestamp('2024-05-28') else 1
            if pd.Timestamp(event['settles_at']) != calendar().loc[valid[lag-1],'close']:
                raise ValueError('Historical T+2/T+1 release mismatch')
            slippage += D(event['quantity'])*raw*adjustment
            checked += 1
    if previous != snapshot['head']:
        raise ValueError('Event hash chain mismatch')
    if len(curve) != len(financial['observed_curve']):
        raise ValueError('Daily audit coverage mismatch')
    for row, independently in zip(curve, financial['observed_curve']):
        if row['date'] != independently['valuation_at'][:10] or D(row['nav']) != D(independently['equity']):
            raise ValueError('Daily NAV differs from independent reconstruction')
        market_value = sum((D(q)*D(prices[s][row['date']]['close']) for s,q in row['positions'].items() if D(q)),D(0))
        reserve = sum((max(D(policy['minimum_fee']),D(q)*D(prices[s][row['date']]['close'])*D(policy['fee_bps'])/10000)
                       for s,q in row['positions'].items() if D(q)),D(0))
        if market_value != D(row['market_value']) or reserve != D(row['exit_fee_reserve']) or D(row['nav'])-reserve != D(row['nav_less_exit_fee_reserve']):
            raise ValueError('Daily source valuation/exit reserve mismatch')
    financial.update(source_fills_checked=checked, modeled_slippage_usd=str(slippage),
                     event_hash_chain='PASS', evidence_type=EVIDENCE)
    return financial


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    actual = datetime.now(timezone.utc).isoformat()
    try:
        policy = read(HERE/'policy.json')
        registration = read(CROSS/'validation_policy_v1.json')
        account = next(a for a in registration['accounts'] if a['market']=='US')
        files = source_paths(policy)
        record = {'schema':'us-ark10-historical-execution.v1','actual_registered_at':actual,
                  'evidence_type':EVIDENCE, 'initial_signal_date':FIRST, 'last_valuation_date':LAST,
                  'account_window':['2023-01-03',LAST], 'strategies':list(STRATEGIES),
                  'account_model':account, 'max_target_gross':registration['max_target_gross'],
                  'policy_variant':'Base latest-annual rule; no retrospective application of Nov4 manual TSLA amendment exception',
                  'price_variant':'Original regular prices plus exact reconciled EXAS candidate; no overlap replacement or return-based source selection',
                  'merger_variant':'Gross105/share claim after completion filing+1h; no cash payment assumed at any later date',
                  'settlement_model':'US exchange sessions excluding federal bank holidays; T+2 before May28 2024, T+1 thereafter; close-time release assumption',
                  'settlement_source':'https://www.sec.gov/compliance/risk-alerts/shortening-securities-transaction-settlement-cycle',
                  'historical_recording_clocks_are_simulated':True, 'unseen_out_of_sample':False,
                  'historical_broker_rules_certified':False, 'original_companyfacts_vintages_verified':False,
                  'sources':{str(p):sha(p) for p in files}, 'orders_enabled':False,'promotion':'NOT_PROMOTED'}
        immutable_json(output/'registration.json', record)
        (output/'code').mkdir()
        for p in [Path(__file__),HERE/'historical_merger_ledger.py',HERE/'historical_execution_audit.py']:
            shutil.copyfile(p,output/'code'/p.name)
        annual, facts, prices, receipts, contract = load_inputs(policy)
        immutable_json(output/'cash_merger_contract.json', contract)
        current = planner.schedule('US','2026-01-01','2026-10-01')
        pd.testing.assert_frame_equal(current, schedule('US','2026-01-01','2026-10-01'))
        planner.schedule, planner.settlement = schedule, settlement  # This process only.
        cal = calendar()
        all_dates = cal.loc[FIRST:LAST].index
        target_dates = [d for d in all_dates if str(d.date()) < LAST and
                        (str(d.date())==FIRST or cal.index[cal.index.get_loc(d)+1].month != d.month)]
        decisions = {str(d.date()):decision(policy,annual,facts,receipts,str(d.date()),contract) for d in target_dates}
        immutable_json(output/'decisions.json', decisions)
        reasons = Counter(st['fundamental'].get('reason','AVAILABLE') for dec in decisions.values() for st in dec['states'].values())
        quality = {'source_rows':{s:len(rows) for s,rows in prices.items()},
                   'factor_member_decisions':sum(len(dec['states']) for dec in decisions.values()),
                   'factor_status_reasons':dict(reasons), 'no_reported_dividend_or_split_in_regular_window':True,
                   'exhaustive_action_certification':False, 'source_calendar_exact':True,
                   'manual_TSLA_exception_backdated':False, 'originals_at_each_decision_verified':False,
                   'calendar_parity_2026':True,
                   'May24_2024_T2_release':settlement('US','2024-05-24'),
                   'May28_2024_T1_release':settlement('US','2024-05-28')}
        immutable_json(output/'input_quality.json',quality)
        sources = output/'sources';sources.mkdir()
        bundles = {}
        for date in all_dates:
            day = str(date.date())
            prior = str(cal.index[cal.index.get_loc(date)-1].date())
            bundle = {'day':day,'market':'US','known_at':(cal.loc[date,'close']+pd.Timedelta(minutes=5)).isoformat(),
                      'actual_generated_at':actual,'evidence_type':EVIDENCE,
                      'historical_recording_clock_is_simulated':True,
                      'bars':{s:{d:rows[d] for d in (prior,day) if d in rows} for s,rows in prices.items()},
                      'actions':{s:[] for s in prices},'forecast_sealed':False,'monthend':day in decisions,
                      'decision':decisions.get(day)}
            path = sources/(day+'.json');immutable_json(path,bundle)
            bundles[day] = {**bundle,'path':str(path),'source_sha256':sha(path)}
        summaries = []
        for name in STRATEGIES:
            folder = output/name;folder.mkdir()
            acct = {**account,'id':name+'_retrospective', 'created_at':bundles[FIRST]['known_at'],
                    'mode':'research_validation_paper','orders_enabled':False,
                    'max_target_gross':registration['max_target_gross'], 'economic_admission':'NOT_PROMOTED',
                    'evidence_type':EVIDENCE,'actual_generated_at':actual,
                    'cash_merger_contract':contract,'adapter_sha256':sha(HERE/'historical_merger_ledger.py'),
                    'historical_recording_clock_is_simulated':True}
            ledger = MergerLedger(acct)

            def seal(day):
                bundle = bundles[day];dec = decisions[day]
                date = pd.Timestamp(day);next_day = cal.index[cal.index.get_loc(date)+1]
                known = (pd.Timestamp(bundle['known_at'])+pd.Timedelta(minutes=1)).isoformat()
                weights = dec['candidate']['reference_weights'] if name==STRATEGIES[0] else dec['control_weights']
                ledger.apply({'id':name+':target:'+day,'kind':'target','known_at':known,
                    'signal_at':cal.loc[date,'close'].isoformat(),'decision_session':day,
                    'execute_at':cal.loc[next_day,'open'].isoformat(),'expires_at':cal.loc[next_day,'close'].isoformat(),
                    'weights':weights,'marks':{s:prices[s].get(day,{}).get('close') for s in prices},
                    'rules':{s:{'known_at':known,'valid_from':known,
                        'valid_until':(cal.loc[next_day,'close']+pd.Timedelta(seconds=1)).isoformat(),
                        'step':'1','min_qty':'1','min_notional':'0','historical_rule_certified':False,
                        'rule_meaning':'DECLARED_WHOLE_SHARE_MODEL'} for s in prices},
                    'source_path':bundle['path'],'source_sha256':bundle['source_sha256'],
                    'evidence_type':EVIDENCE,'historical_recording_clock_is_simulated':True})

            seal(FIRST);curve=[]
            for date in all_dates[1:]:
                day=str(date.date());bundle=bundles[day]
                if day==contract['recognized_at'][:10]:
                    ledger.apply({'id':name+':EXAS:cash-merger','kind':'cash_merger_entitlement',
                        'symbol':'EXAS','known_at':contract['recognized_at'],'recognized_at':contract['recognized_at'],
                        'eligible_quantity':str(ledger.positions['EXAS']),'gross_per_share':contract['gross_per_share'],
                        'source_sha256':contract['completion_source_sha256'],'source_path':contract['completion_source_path'],
                        'evidence_type':EVIDENCE,'historical_recording_clock_is_simulated':True})
                events,_=planner.build_plan(ledger,bundle,acct,bundle['known_at'],allow_targets=False)
                for event in events:
                    event.update(evidence_type=EVIDENCE,historical_recording_clock_is_simulated=True)
                    ledger.apply(event)
                curve.append(detail(ledger,day))
                if day in decisions:seal(day)
                if day.endswith('12-29') or day.endswith('12-31'):
                    print(json.dumps({'progress':name,'processed_through':day,'events':len(ledger.events)}),flush=True)
            snapshot=ledger.snapshot()
            audit=audit_prices_and_chain(acct,ledger.events,snapshot,curve,prices)
            annual_returns={};start=D(acct['initial_cash'])
            for year in ('2023','2024','2025','2026'):
                rows=[row for row in curve if row['date'].startswith(year)]
                annual_returns[year]={'window':[rows[0]['date'],rows[-1]['date']],
                                     'continuous_account_return':str(D(rows[-1]['nav'])/start-1)}
                start=D(rows[-1]['nav'])
            summary={'strategy':name,'evidence_type':EVIDENCE,
                     'trading_cost_net_NAV_including_gross_merger_claim':metrics([r['nav'] for r in curve],acct['initial_cash']),
                     'NAV_less_hypothetical_close_exit_fee_reserve':metrics([r['nav_less_exit_fee_reserve'] for r in curve],acct['initial_cash']),
                     'continuous_subperiods':annual_returns,
                     'daily_average_gross_exposure':str(sum((D(r['gross_exposure']) for r in curve),D(0))/len(curve)),
                     'end_cash':snapshot['cash'],'end_receivables':snapshot['receivables'],
                     'targets':len(decisions),'orders':len(snapshot['orders']),'fills':len(snapshot['fills']),
                     'canceled_unfilled_or_partial_orders':sum(o['status']=='canceled' for o in snapshot['orders'].values()),
                     'paid_model_fees':audit['total_fees'],'modeled_slippage':audit['modeled_slippage_usd'],
                     'independent_arithmetic':audit['arithmetic_audit'],'promotion':'NOT_PROMOTED','orders_enabled':False}
            immutable_json(folder/'events_and_snapshot.json',{'events':ledger.events,'snapshot':snapshot})
            immutable_json(folder/'daily_curve.json',curve)
            immutable_json(folder/'audit.json',audit)
            immutable_json(folder/'summary.json',summary)
            summaries.append(summary)
            print(json.dumps(summary),flush=True)
        for path,expected in record['sources'].items():
            if sha(path)!=expected:raise ValueError('Source changed during replay: '+path)
        immutable_json(output/'summary.json',{'actual_completed_at':datetime.now(timezone.utc).isoformat(),
            'registration_sha256':sha(output/'registration.json'),'evidence_type':EVIDENCE,'accounts':summaries,
            'limits':['Known-history scenario; no untouched OOS or prospective profit.',
                      'Current-vintage companyfacts, exact accession, acceptance+1h; original versions not all independently verified.',
                      'EXAS price candidate retains unresolved vendor semantics; fixed narrow cohort is not the whole market.',
                      'Merger gross claim included in NAV but never reinvested; withholding/fees and actual broker payment unknown.',
                      'Whole-share/open-price, capacity, costs and close-time settlement are explicit models, not broker receipts.',
                      'Exit-fee reserve is not actual liquidation and excludes exit slippage.',
                      'Target gross matching does not imply equal realized risk or exposure.'],
            'promotion':'NOT_PROMOTED','orders_enabled':False})
    except Exception as error:
        immutable_json(output/'failure.json',{'actual_failed_at':datetime.now(timezone.utc).isoformat(),
            'error':f'{type(error).__name__}: {error}','evidence_type':EVIDENCE,'promotion':'NOT_PROMOTED'})
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    run(parser.parse_args().output.resolve())
