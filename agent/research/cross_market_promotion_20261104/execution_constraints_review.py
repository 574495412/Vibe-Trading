"""Review frozen quantity/cash assumptions without modifying any live account.

HK capital cases and crypto depth sweeps are snapshot diagnostics, not historical
returns or future orders. The rotation example uses explicitly synthetic bars.
"""
from __future__ import annotations
import copy
from datetime import datetime,timezone
from decimal import Decimal,ROUND_CEILING
import json
from pathlib import Path
import pandas as pd
try:
    from .market_inputs import ROOT,HK,LOADERS,checked,read,sha
    from .paper_ledger import D,Ledger,floor_quantity
    from .paper_store import Store,immutable_json
    from .validation_accounts import build_plan
    from .independent_audit import reconstruct
except ImportError:
    from market_inputs import ROOT,HK,LOADERS,checked,read,sha
    from paper_ledger import D,Ledger,floor_quantity
    from paper_store import Store,immutable_json
    from validation_accounts import build_plan
    from independent_audit import reconstruct


def hk_review(bundle,account):
    rule_paths=[p for p in (HK/'data').glob('venue_rules*/rules.json') if read(p)['effective_date_hk']==bundle['execute_at'][:10]]
    if not rule_paths:raise ValueError('No official rule observation for reference next session')
    rule_path=max(rule_paths,key=lambda p:read(p)['observed_at']);rules=read(rule_path)
    if sha(rule_path.parent/'ListOfSecurities.xlsx')!=rules['source']['sha256']:raise ValueError('HKEX rules changed')
    lots={r['symbol']:D(r['board_lot']) for r in rules['symbols']}
    cases=[]
    for capital in ['100000','250000','500000','1000000']:
        cash=D(capital);rows=[];reference_value=D(0);estimated_spend=D(0)
        for symbol,weight in bundle['weights'].items():
            w=D(weight);price=D(bundle['bars'][symbol][bundle['day']]['close']);lot=lots[symbol]
            quantity=floor_quantity(cash*w/price,lot);value=quantity*price
            slipped=price*(1+D(account['slippage_bps'])/10000)
            fee=max(D(account['minimum_fee']),quantity*slipped*D(account['fee_bps'])/10000) if quantity else D(0)
            estimated_spend+=quantity*slipped+fee;reference_value+=value
            rows.append({'symbol':symbol,'target_weight':str(w),'reference_close':str(price),'board_lot':str(lot),
                'modeled_quantity':str(quantity),'reference_notional':str(value),
                'capital_for_one_target_lot_at_reference_price':str((price*lot/w).quantize(Decimal('.01'),rounding=ROUND_CEILING)),
                'modeled_entry_fee_at_reference_plus_slippage':str(fee)})
        cases.append({'capital_hkd':capital,'target_gross':str(sum(map(D,bundle['weights'].values()))),
            'reference_gross_after_lot_rounding':str(reference_value/cash),
            'nonzero_selected_members':sum(D(r['modeled_quantity'])>0 for r in rows),
            'illustrative_entry_cash_spend':str(estimated_spend),'rows':rows})
    # Price sources need not report precisely identical volume. Check scale,
    # without silently multiplying or replacing either frozen source.
    observation=read(bundle['path']);folder=Path(bundle['path']).parent
    nominal=Path(observation['capture_files']['nominal_manifest_path']).parent
    ratios=[]
    for symbol in account['symbols']:
        one=pd.read_csv(nominal/(symbol+'.csv'),index_col='date')
        two=pd.read_csv(folder/'yahoo'/(symbol+'.csv'),index_col='date')
        dates=one.index.intersection(two.index)[-20:];r=one.loc[dates,'volume']/two.loc[dates,'volume']
        if len(r)!=20 or (r<=0).any() or r.isna().any():raise ValueError('Invalid volume comparison sample')
        ratios.append({'symbol':symbol,'common_sessions':len(r),'median_ratio':float(r.median()),
                       'min_ratio':float(r.min()),'max_ratio':float(r.max()),
                       'hundredfold_scale_disagreement_observed':bool(((r>50)|(r<.02)).any())})
    return {'source':bundle['path'],'source_sha256':bundle['source_sha256'],'reference_session':bundle['day'],
            'venue_rules':str(rule_path),'venue_rules_sha256':sha(rule_path),'rule_effective_date':rules['effective_date_hk'],
            'cases':cases,'volume_scale_comparison':ratios,'actual_orders_created':0,
            'limits':'Mid-month observation, not the Nov30 decision. Current board lots are not historical rules. Close-price quantities and fee illustration are not future fills. No capital choice made from these cases.'}


def depth_average(levels,quantity):
    remaining=quantity;cost=D(0)
    for price,size in levels:
        price,size=D(price),D(size)
        if price<=0 or size<=0:raise ValueError('Invalid depth level')
        take=min(size,remaining);cost+=take*price;remaining-=take
        if not remaining:return cost/quantity
    return None


def crypto_review(bundle):
    observation=read(bundle['path']);manifest=checked(observation['manifest_path'],observation['input_sha256']['manifest'])
    folder=Path(observation['manifest_path']).parent;records={r['name']:r for r in manifest['records']};rows=[]
    for symbol in ['BTCUSDT','ETHUSDT']:
        r=records[symbol+'_depth'];book=checked(folder/r['path'],r['sha256'])
        bid,ask=D(book['bids'][0][0]),D(book['asks'][0][0])
        if bid<=0 or ask<bid:raise ValueError('Crossed/invalid depth book')
        mid=(bid+ask)/2;rule=bundle['rules'][symbol]
        quantity=floor_quantity(D('400')/mid,D(rule['step']))
        buy=depth_average(book['asks'],quantity);sell=depth_average(book['bids'],quantity)
        rows.append({'symbol':symbol,'capture_received_at':r['received_utc'],'depth_sha256':r['sha256'],
            'current_observed_rule_weight':str(bundle['weights'][symbol]),'scenario_reference_budget_usdt':'400',
            'scenario_quantity':str(quantity),'book_mid':str(mid),'full_quantity_observed_in_both_sides':buy is not None and sell is not None,
            'buy_impact_bps_vs_snapshot_mid':None if buy is None else str((buy/mid-1)*10000),
            'sell_impact_bps_vs_snapshot_mid':None if sell is None else str((1-sell/mid)*10000),
            'minimum_notional':rule['min_notional'],'rule_notional_satisfied_at_snapshot':quantity*mid>=D(rule['min_notional'])})
    return {'source':bundle['path'],'source_sha256':bundle['source_sha256'],'rows':rows,'actual_orders_created':0,
            'limits':'One archived depth snapshot and hypothetical 400 USDT per asset. Current signals are retained separately. This is not observed future execution, queue priority, actual fee or a guarantee of the frozen 6bps slippage allowance.'}


def us_review(account):
    directory=ROOT/'runtime/validation_accounts'/account['id']
    with Store(directory) as store:
        ledger=store.ledger;target=next(e for e in reversed(ledger.events) if e['kind']=='target');rows=[]
        for oid,order in ledger.book.orders.items():
            symbol=order.request.symbol;price=D(target['marks'][symbol]);quantity=order.request.qty
            notional=price*quantity
            rows.append({'symbol':symbol,'sealed_quantity':str(quantity),'reference_notional':str(notional),
                         'status':order.status,'execute_at':ledger.schedules[oid]['execute_at']})
        gross=sum((D(r['reference_notional']) for r in rows),D(0))/D(account['initial_cash'])
        return {'candidate':account['id'],'source':target['source_path'],'source_sha256':target['source_sha256'],
                'target_gross':str(sum(map(D,target['weights'].values()))),'reference_gross_after_whole_shares':str(gross),
                'sealed_order_count':len(rows),'fill_count':len(ledger.fills),'orders':rows,
                'limits':'Original sealed reference prices, not current executable quotes. Current ARK10 forward account does not inherit the old strict26 performance.'}


def rotation_example(output):
    """Synthetic A-to-B rotation through the unchanged forward account engine."""
    folder=output/'synthetic_rotation';folder.mkdir()
    origin=folder/'fixture.json';immutable_json(origin,{'evidence_type':'SYNTHETIC_NOT_MARKET_DATA',
        'prices':{'A':'10','B':'10'},'daily_volume':'10000000','board_lot':'100','purpose':'Reveal settled-cash and day-order behavior, not profitability.'})
    p={'id':'synthetic_only','mode':'research_validation_paper','orders_enabled':False,'market':'HK','currency':'HKD',
       'symbols':['A','B'],'initial_cash':'100000','max_target_gross':'.8','fee_bps':'50','minimum_fee':'15','slippage_bps':'10',
       'created_at':'2026-11-04T09:00:00Z'}
    ledger=Ledger(p);rule={'known_at':p['created_at'],'valid_from':p['created_at'],'valid_until':'2026-11-15T00:00:00Z',
                          'step':'100','min_qty':'100','min_notional':'0'}
    def target(identity,known,day,weights):
        ledger.apply({'id':identity,'kind':'target','known_at':known,'source_path':str(origin),'source_sha256':sha(origin),
            'signal_at':known,'execute_at':day+'T01:30:00Z','expires_at':day+'T08:00:00Z','weights':weights,
            'marks':{'A':'10','B':'10'},'rules':{'A':rule,'B':rule},'synthetic_not_market_data':True})
    def advance(day):
        b={'market':'HK','known_at':day+'T09:00:00Z','day':day,'close_at':day+'T08:00:00Z',
           'bars':{s:{str(d.date()):{'open':'10','close':'10','high':'11','low':'9','volume':'10000000'}
                      for d in pd.date_range('2026-11-03',day)} for s in ['A','B']},
           'actions':{},'weights':{},'eligible':{'A':True,'B':True},'forecast_sealed':False,'monthend':False}
        file=folder/(day+'.json');immutable_json(file,{'evidence_type':'SYNTHETIC_NOT_MARKET_DATA',**b})
        b.update(path=str(file),source_sha256=sha(file))
        for e in build_plan(ledger,b,p,b['known_at'],allow_targets=False)[0]:ledger.apply(e)
    target('first','2026-11-04T09:01:00Z','2026-11-05',{'A':'.8','B':'0'});advance('2026-11-05')
    target('rotate','2026-11-05T09:01:00Z','2026-11-06',{'A':'0','B':'.8'});advance('2026-11-06')
    before=ledger.snapshot();advance('2026-11-10');after=ledger.snapshot()
    arithmetic=reconstruct(p,ledger.events,after)
    # Hand calculation: entry costs480.4 + sale costs479.6 + second buy114.095.
    assert ledger.equity()==D('98925.905') and ledger.positions['B']==D('1900')
    assert D(before['receivables'][next(iter(before['receivables']))]['amount'])==D('79920')
    assert D(after['cash'])==D('79925.905') and not after['receivables']
    immutable_json(folder/'events_and_result.json',{'evidence_type':'SYNTHETIC_NOT_MARKET_DATA','events':ledger.events,
                                                  'before_settlement':before,'after_settlement':after,'arithmetic_audit':arithmetic})
    order=before['orders']['rotate:B']
    return {'evidence_type':'SYNTHETIC_NOT_MARKET_DATA','economic_profitability_evidence':False,
            'wanted_B_quantity':order['request']['qty'],'filled_B_quantity':order['filled_qty'],'end_of_day_order_status':order['status'],
            'cash_before_settlement':before['cash'],'unsettled_sale_receivable':'79920',
            'cash_after_settlement':after['cash'],'B_quantity_after_settlement':after['positions']['B'],
            'independent_arithmetic':arithmetic['arithmetic_audit'],
            'consequence':'Under this frozen settled-cash-only model, same-day rotation buys are reduced; unfilled day orders expire, and settlement alone does not rebuild the monthly target. This differs from the fractional historical model that immediately reinvests sale proceeds.'}


def main():
    now=datetime.now(timezone.utc);out=ROOT/'runtime'/('execution_review_'+now.strftime('%Y%m%dT%H%M%S%fZ'));out.mkdir()
    policy=read(ROOT/'validation_policy_v1.json');accounts={a['market']:a for a in policy['accounts']}
    immutable_json(out/'registration.json',{'registered_at':now.isoformat(),'purpose':'Predefined execution diagnostics, not return optimization or a new paper strategy.',
        'hk_capitals':['100000','250000','500000','1000000'],'crypto_book_scenario_usdt_per_asset':'400',
        'code_sha256':sha(__file__),'frozen_policy_sha256':sha(ROOT/'validation_policy_v1.json'),
        'planner_sha256':sha(ROOT/'validation_accounts.py'),'ledger_sha256':sha(ROOT/'paper_ledger.py'),
        'orders_enabled':False})
    (out/'code').mkdir()
    for name in ['execution_constraints_review.py','validation_accounts.py','paper_ledger.py','market_inputs.py','independent_audit.py']:
        (out/'code'/name).write_bytes((ROOT/name).read_bytes())
    report={'checked_at':now.isoformat(),'hong_kong':hk_review(LOADERS['HK'](),accounts['HK']),
            'us':us_review(accounts['US']),'crypto':crypto_review(LOADERS['CRYPTO']()),
            'synthetic_rotation':rotation_example(out),'promotion':'NOT_PROMOTED','orders_enabled':False,
            'actual_forward_accounts_changed':False}
    immutable_json(out/'review.json',report)
    print(json.dumps({'report':str(out/'review.json'),'hk_cases':[{k:c[k] for k in ['capital_hkd','reference_gross_after_lot_rounding','nonzero_selected_members']} for c in report['hong_kong']['cases']],
        'us':{k:report['us'][k] for k in ['target_gross','reference_gross_after_whole_shares','sealed_order_count','fill_count']},
        'crypto':report['crypto']['rows'],'rotation':report['synthetic_rotation']},indent=2))


if __name__=='__main__':main()
