"""Fresh-process persisted full replay, source-fill checks and segment metrics."""
import argparse
from datetime import datetime,timezone
from decimal import Decimal,localcontext
import json
from pathlib import Path

import execution_scenario_2026 as base


def check_metrics(curve,start,end,initial):
    selected=[r for r in curve if start<=r['date']<end];earlier=[r for r in curve if r['date']<start]
    value=Decimal(earlier[-1]['nav_less_exit_fees']) if earlier else Decimal(initial)
    peak=value;drawdown=Decimal(0)
    for row in selected:
        current=Decimal(row['nav_less_exit_fees']);peak=max(peak,current);drawdown=max(drawdown,(peak-current)/peak)
    return {'net_return':Decimal(selected[-1]['nav_less_exit_fees'])/value-1,'max_close_drawdown':drawdown,
            'sessions':len(selected),'end_value':Decimal(selected[-1]['nav_less_exit_fees'])}


def main(root):
    root=root.resolve();registration=json.loads((root/'registration.json').read_text());frozen_verifier=base.run.sha(__file__)
    for path,digest in registration['sources'].items():
        if base.run.sha(path)!=digest:raise ValueError('Registered source changed')
    bundles={}
    for path in sorted((root/'sources').glob('*.json')):
        obj=json.loads(path.read_text());bundles[obj['day']]={**obj,'path':str(path),'source_sha256':base.run.sha(path)}
    cal=base.scenario_schedule('HK','2024-01-01','2027-01-01')
    decisions={r['date']:r for r in json.loads((root/'decisions.json').read_text())}
    reports=[];target_sets=[]
    with localcontext() as context:
        context.prec=50
        for name in registration['strategies']:
            folder=root/name;saved=json.loads((folder/'events_and_snapshot.json').read_text());events,snapshot=saved['events'],saved['snapshot']
            curve=json.loads((folder/'daily_curve.json').read_text());summary=json.loads((folder/'summary.json').read_text())
            policy=snapshot['policy'];audit=base.audit_scenario(policy,events,snapshot,curve,bundles,cal)
            targets=[e for e in events if e['kind']=='target'];target_sets.append(targets)
            if len(targets)!=23 or len(curve)!=453:raise ValueError('Incomplete scenario')
            for target in targets:
                selected=decisions[target['decision_session']]['weights'] if name==registration['strategies'][0] else {s:.08 for s in policy['symbols']}
                if {s:Decimal(v) for s,v in target['weights'].items()}!={s:Decimal(str(selected.get(s,0))) for s in policy['symbols']}:raise ValueError('Saved target differs from fixed decision')
            windows={}
            for label,start,end in [('2025','2025-01-01','2026-01-01'),('2026_ytd_continuous','2026-01-01','2026-11-05')]:
                calculated=check_metrics(curve,start,end,policy['initial_cash']);reported=summary['windows'][label]
                for key,value in calculated.items():
                    if abs(value-Decimal(str(reported[key])))>Decimal('1e-20'):raise ValueError('Saved segment metric mismatch')
                windows[label]={k:str(v) for k,v in calculated.items()}
            compound=(1+Decimal(windows['2025']['net_return']))*(1+Decimal(windows['2026_ytd_continuous']['net_return']))-1
            if abs(compound-Decimal(summary['nav_less_exit_fees_metrics']['net_return']))>Decimal('1e-20'):raise ValueError('Continuous subperiods fail compounding')
            print(json.dumps({'strategy':name,'independent_source_arithmetic':audit['arithmetic_audit'],'restoring_events':len(events)}),flush=True)
            base.Ledger.restore(policy,events,snapshot)
            reports.append({'strategy':name,'events_restored':len(events),'source_fill_checks':audit['source_fill_checks'],
                            'daily_marks_checked':len(curve),'targets_checked':len(targets),'windows':windows,
                            'events_sha256':base.run.sha(folder/'events_and_snapshot.json'),'curve_sha256':base.run.sha(folder/'daily_curve.json'),
                            'summary_sha256':base.run.sha(folder/'summary.json'),'all_consistent':True})
    for pair in zip(*target_sets):
        for key in ['decision_session','signal_at','execute_at','expires_at','marks','rules','source_path','source_sha256']:
            if pair[0][key]!=pair[1][key]:raise ValueError('Different paired execution/source assumptions')
    if base.run.sha(__file__)!=frozen_verifier:raise ValueError('Verifier changed during run')
    result={'verified_at_utc':datetime.now(timezone.utc).isoformat(),'verifier_sha256':frozen_verifier,
            'registered_sources_checked':len(registration['sources']),'paired_targets':23,'accounts':reports,'all_consistent':True,
            'evidence_type':registration['evidence_type'],'orders_enabled':False,'promotion':'NOT_PROMOTED',
            'limits':'Same-source independent arithmetic and native event restore. Historical board lots/current rules remain explicit assumptions; not independent prospective validation.'}
    base.immutable_json(root/'persisted_native_verification.json',result)
    print(json.dumps({'accounts':len(reports),'events_restored':sum(r['events_restored'] for r in reports),
                      'fills':sum(r['source_fill_checks'] for r in reports),'all_consistent':True}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);main(p.parse_args().root)
