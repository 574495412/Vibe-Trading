"""Extend the frozen HK execution diagnostic to the entire 2025 holdout.

All history was already seen. Uses the same native account, fixed factor and
current board-lot scenario as the 2026 diagnostic; never changes forward state.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import statistics

import pandas as pd
import execution_scenario_2026 as base

ROOT=Path(__file__).resolve().parent
NAMES=base.NAMES


def period(curve,start,end,initial):
    selected=[r for r in curve if start<=r['date']<end];prior=[r for r in curve if r['date']<start]
    value=prior[-1]['nav_less_exit_fees'] if prior else initial
    return base.metrics([r['nav_less_exit_fees'] for r in selected],value)


def main(output):
    output=output.resolve();output.mkdir(parents=True,exist_ok=False);actual=datetime.now(timezone.utc).isoformat()
    registration=json.loads((base.CROSS/'validation_policy_v1.json').read_text())
    account=next(a for a in registration['accounts'] if a['market']=='HK')
    rules=json.loads(base.RULE_PATH.read_text());p,cal,frames,quality=base.run.inputs(ROOT/'data/capture_20261104_v2',ROOT/'data/tencent_20261104')
    files=[Path(__file__),Path(base.__file__),ROOT/'run.py',ROOT/'protocol.json',ROOT/'source_amendment_v1.json',base.RULE_PATH,
           base.RULE_PATH.parent/'ListOfSecurities.xlsx',base.CROSS/'validation_policy_v1.json',base.CROSS/'validation_accounts.py',
           base.CROSS/'paper_ledger.py',base.CROSS/'independent_audit.py',base.CROSS/'market_inputs.py',
           base.CROSS.parents[1]/'src/tools/paper_trade/order_lifecycle.py',ROOT/'supplement_2026.py']
    files += [Path(m.__file__) for m in base.run.MODULES]
    for folder in [ROOT/'data/capture_20261104_v2',ROOT/'data/tencent_20261104']:
        files += [folder/'manifest.json',*sorted(folder.glob('*.csv'))]
    files += [ROOT/'data/company_actions_20261105'/n for n in ['jd_interim2022.pdf','meituan_declaration.pdf']]
    record={'actual_registered_at_utc':actual,'evidence_type':base.EVIDENCE,'window':['2025-01-02','2026-11-04'],
            'strategies':NAMES,'account_model':account,'max_target_gross':registration['max_target_gross'],
            'rule_assumption':'Apply Nov5 2026 current board lots to all past dates as an explicit counterfactual. Not historical lot certification.',
            'rules_observed_at':rules['observed_at'],'rules_effective_date':rules['effective_date_hk'],'historical_lots_verified':False,
            'purpose':'Cover the 2025 retrospective holdout with the current whole-lot/cost/settlement model and its fixed equal-weight comparator; no return-based choice or parameter change.',
            'costs':'Original 100000 HKD; 50bp per side/min15, 10bp adverse next open, previous-day 0.1% volume, T+2 sale cash at close, unpaid dividends nonspendable.',
            'historical_recording_clock_not_actual':True,'unseen_out_of_sample':False,
            'sources':{str(f):base.run.sha(f) for f in files},'promotion':'NOT_PROMOTED','orders_enabled':False}
    base.immutable_json(output/'registration.json',record);code=output/'code';code.mkdir()
    for path in [Path(__file__),Path(base.__file__),ROOT/'run.py',base.CROSS/'validation_accounts.py',base.CROSS/'paper_ledger.py',base.CROSS/'independent_audit.py']:
        shutil.copy2(path,code/path.name)
    scores,checks=base.run.score_panels(p,frames);first=cal.index[cal.index<pd.Timestamp('2025-01-01')][-1]
    historical=cal.loc['2025-01-01':'2026-11-04'];wide=base.scenario_schedule('HK','2024-01-01','2027-01-01')
    for field in ['open','close']:
        if not (historical[field]==wide.loc[historical.index,field]).all():raise ValueError('Source and native execution calendars differ')
    earliest=cal.index[cal.index.get_loc(first)-252]
    actions=base.source_actions(ROOT/'data/capture_20261104_v2')
    if any(earliest<pd.Timestamp(a['ex_date'])<pd.Timestamp('2026-11-05') for a in actions):raise ValueError('Known unsupported action overlaps causal inputs')
    if base.run.sha(base.RULE_PATH.parent/'ListOfSecurities.xlsx')!=rules['source']['sha256']:raise ValueError('Lot workbook changed')
    base.planner.schedule=base.scenario_schedule
    formation_days=[first]+[d for d in sorted(base.run.monthly_dates(cal)) if '2025-01-01'<=str(d.date())<'2026-11-05']
    decision_rows=[];maximum=0.
    for date in formation_days:
        i=cal.index.get_loc(date);raw={}
        for s in p['members']:
            xs=frames[s].total_return_index.iloc[i-252:i+1].tolist();returns=[b/a-1 for a,b in zip(xs,xs[1:])]
            raw[s]=(xs[-22]/xs[0]-1)/statistics.stdev(returns[-63:])
        mean,sd=statistics.mean(raw.values()),statistics.stdev(raw.values());scalar={s:(v-mean)/sd for s,v in raw.items()}
        for s,v in scalar.items():
            error=abs(v-float(scores[NAMES[0]].at[date,s]));maximum=max(maximum,error)
            if error>1e-8:raise ValueError('Native and scalar factor differ')
        chosen=sorted(scalar,key=lambda s:(-scalar[s],s))[:3]
        native=base.run.pick(p,frames,scores,NAMES[0],date)
        if set(chosen)!=set(native):raise ValueError('Scalar selection mismatch')
        decision_rows.append({'date':str(date.date()),'weights':native,'independent_scores':scalar})
    base.immutable_json(output/'decisions.json',decision_rows)
    base.immutable_json(output/'input_quality.json',{'calendar_sessions':len(historical),'signal_warmup_begin':str(earliest.date()),
        'known_action_overlap':False,'all_actions_certified':False,'same_execution_calendar':True,'scalar_cells':len(formation_days)*len(p['members']),
        'max_scalar_error':maximum,'original_price_quality':quality,'module_checks':checks})
    bundles={};source_dir=output/'sources';source_dir.mkdir();symbols=account['symbols']
    for date in [first]+list(historical.index):
        previous=cal.index[cal.index.get_loc(date)-1];day=str(date.date())
        if any(not frames[s].at[d,'valid'] for s in symbols for d in [previous,date]):raise ValueError('Incomplete fixed universe inputs')
        content={'evidence_type':base.EVIDENCE,'actual_generated_at':actual,'historical_recording_clock_not_actual':True,
                 'market':'HK','day':day,'known_at':(wide.loc[date,'close']+pd.Timedelta(minutes=5)).isoformat(),
                 'bars':{s:{str(d.date()):{k:str(frames[s].at[d,k]) for k in ['open','high','low','close','volume']} for d in [previous,date]} for s in symbols},
                 'actions':{s:([{'kind':'dividends','date':day,'amount':str(frames[s].at[date,'dividend'])}] if frames[s].at[date,'dividend'] else []) for s in symbols},
                 'forecast_sealed':False,'monthend':False}
        path=source_dir/(day+'.json');base.immutable_json(path,content);bundles[day]={**content,'path':str(path),'source_sha256':base.run.sha(path)}
    lots={r['symbol']:str(r['board_lot']) for r in rules['symbols']};summaries=[]
    for name in NAMES:
        folder=output/name;folder.mkdir()
        policy={**account,'id':name+'_retrospective_2025_2026','mode':'research_validation_paper','orders_enabled':False,
                'max_target_gross':registration['max_target_gross'],'created_at':bundles[str(first.date())]['known_at'],
                'evidence_type':base.EVIDENCE,'historical_recording_clock_not_actual':True,'actual_generated_at':actual,
                'historical_lots_verified':False,'economic_admission':'NOT_PROMOTED'}
        ledger=base.Ledger(policy)
        def seal(date):
            day=str(date.date());bundle=bundles[day];known=(pd.Timestamp(bundle['known_at'])+pd.Timedelta(minutes=1)).isoformat()
            following=wide.index[wide.index.get_loc(date)+1];weights=base.run.pick(p,frames,scores,name,date)
            if weights is None:raise ValueError('Unknown required signal')
            event={'id':name+':target:'+day,'kind':'target','known_at':known,'decision_session':day,'signal_at':wide.loc[date,'close'].isoformat(),
                   'execute_at':wide.loc[following,'open'].isoformat(),'expires_at':wide.loc[following,'close'].isoformat(),
                   'weights':{s:str(weights.get(s,0)) for s in symbols},'marks':{s:bundle['bars'][s][day]['close'] for s in symbols},
                   'source_path':bundle['path'],'source_sha256':bundle['source_sha256'],'evidence_type':base.EVIDENCE,'historical_recording_clock_not_actual':True,
                   'rules':{s:{'known_at':known,'valid_from':known,'valid_until':(wide.loc[following,'close']+pd.Timedelta(seconds=1)).isoformat(),
                               'step':lots[s],'min_qty':lots[s],'min_notional':'0','actual_rule_observed_at':rules['observed_at'],
                               'historical_rule_certified':False,'rule_meaning':'COUNTERFACTUAL_CURRENT_LOT_ASSUMPTION'} for s in symbols}}
            ledger.apply(event)
        seal(first);curve=[]
        for date in historical.index:
            day=str(date.date());bundle=bundles[day]
            events,_=base.planner.build_plan(ledger,bundle,policy,bundle['known_at'],allow_targets=False)
            for event in events:
                event.update(evidence_type=base.EVIDENCE,historical_recording_clock_not_actual=True);ledger.apply(event)
            curve.append(base.detail(ledger,day))
            if date in formation_days:seal(date)
        snapshot=ledger.snapshot();audit=base.audit_scenario(policy,ledger.events,snapshot,curve,bundles,wide)
        summary={'strategy':name,'evidence_type':base.EVIDENCE,'initial_cash_hkd':policy['initial_cash'],
                 'nav_metrics':base.metrics([r['nav'] for r in curve],policy['initial_cash']),
                 'nav_less_exit_fees_metrics':base.metrics([r['nav_less_exit_fees'] for r in curve],policy['initial_cash']),
                 'windows':{label:period(curve,start,end,policy['initial_cash']) for label,start,end in
                     [('2025','2025-01-01','2026-01-01'),('2026_ytd_continuous','2026-01-01','2026-11-05')]},
                 'daily_average_gross_exposure':str(sum((base.D(r['gross_exposure']) for r in curve),base.D(0))/len(curve)),
                 'targets':len(formation_days),'orders':len(snapshot['orders']),'fills':len(snapshot['fills']),
                 'canceled_unfilled_or_partial_orders':sum(o['status']=='canceled' for o in snapshot['orders'].values()),
                 'total_paid_model_fees':audit['total_fees'],'total_modeled_execution_slippage':audit['modeled_execution_slippage_hkd'],
                 'end_dividend_receivables':curve[-1]['dividend_receivable'],'independent_arithmetic':audit['arithmetic_audit'],
                 'promotion':'NOT_PROMOTED','orders_enabled':False}
        for key in ['net_return','max_close_drawdown']:
            if abs(base.D(summary['nav_less_exit_fees_metrics'][key])-base.D(audit['independent_fee_reserve_metrics'][key]))>base.D('1e-20'):raise ValueError('Metric audit failed')
        for file,value in [('events_and_snapshot.json',{'events':ledger.events,'snapshot':snapshot}),('daily_curve.json',curve),('audit.json',audit),('summary.json',summary)]:base.immutable_json(folder/file,value)
        summaries.append(summary);print(json.dumps({'strategy':name,'windows':summary['windows'],'all':summary['nav_less_exit_fees_metrics'],'fills':summary['fills']}),flush=True)
    if any(base.run.sha(p)!=h for p,h in record['sources'].items()):raise ValueError('Registered file changed')
    base.immutable_json(output/'summary.json',{'actual_completed_at':datetime.now(timezone.utc).isoformat(),'accounts':summaries,
        'registration_sha256':base.run.sha(output/'registration.json'),'evidence_type':base.EVIDENCE,'promotion':'NOT_PROMOTED','orders_enabled':False})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);main(parser.parse_args().output)
