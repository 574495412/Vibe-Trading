"""Fresh-process verification, without importing the experimental calculator."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ..us_factor_promotion_20261104 import historical_execution as h
from ..us_factor_promotion_20261104.historical_merger_ledger import MergerLedger
from ..cross_market_promotion_20261104.paper_store import immutable_json

HERE=Path(__file__).resolve().parent
D=h.D
NAMES=('conservative_profitability','original_negaccr','matched_gross_equal_weight')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify():
    out=HERE/'results'; protocol=h.read(HERE/'protocol.json')
    seal=h.read(out/'implementation_seal.json')
    require(h.sha(HERE/'protocol.json')==seal['protocol_sha256'],'Protocol changed')
    require(protocol['registered_at_utc'] < seal['started_at_utc'],'Registration chronology')
    for path, expected in (protocol['sources'] | seal['code']).items():
        require(h.sha(path)==expected,'Registered source changed: '+path)
    decisions=h.read(out/'decisions.json')
    old=h.read(h.HERE/'historical_execution_20261105_v1/decisions.json')
    require(set(decisions)==set(old),'Decision dates changed')
    score_count=unknown=0; diagnostics={n:Counter() for n in NAMES[:2]}
    for day,dec in decisions.items():
        require(dec['original']==old[day], 'Original extraction changed')
        scores={}; usable=[]
        for s,state in dec['original']['states'].items():
            if state['eligible_for_reference_weights']: usable.append(s)
            f=state['fundamental']; new=dec['new']['states'][s]['fundamental']
            if f['status']!='AVAILABLE':
                require(new==f,'Unknown filled'); unknown+=1; continue
            require(new['facts_usd']==f['facts_usd'],'Source financial values changed')
            require(new['filing_available_at_utc']==f['filing_available_at_utc'],'Filing time changed')
            require(h.pd.Timestamp(f['filing_available_at_utc'])<=h.pd.Timestamp(dec['original']['asof']),'Future filing')
            v=f['facts_usd']; a,b,total=D(v['cfo']),D(v['income']),D(v['assets'])
            # Independent algebraic identity; no import of candidate implementation.
            expected=(a+b-abs(a-b))/(2*total)
            require(abs(D(new['score'])-expected)<D('1e-35'),'Incorrect score')
            require(abs(D(new['core_score'])-expected)<D('1e-12'),'Incorrect vector score')
            score_count+=1
            if s in usable: scores[s]=expected
        ranked=sorted(scores,key=lambda s:(-scores[s],s))
        selected=ranked[:5] if len(ranked)>=5 else []
        require(dec['new']['allocation']['selected']==selected,'Incorrect selection')
        weights={s:D('0.032') if s in usable else D(0) for s in dec['original']['states']}
        for s in selected: weights[s]+=D('0.48')*len(scores)/10/5
        require(weights=={s:D(w) for s,w in dec['weights'][NAMES[0]].items()},'Incorrect target')
        require(dec['weights'][NAMES[1]]==dec['original']['candidate']['reference_weights'],'Changed original target')
        require(dec['weights'][NAMES[2]]==dec['original']['control_weights'],'Changed control target')
        gross=sum(weights.values())
        for name in NAMES:
            residual=gross-sum(map(D,dec['weights'][name].values()))
            require(0<=residual<D('1e-17'),'Target gross differs')
        for name, selected in ((NAMES[0],selected),(NAMES[1],dec['original']['candidate']['selected'])):
            for s in selected:
                v=dec['original']['states'][s]['fundamental']['facts_usd']
                diagnostics[name]['selected_slots']+=1
                diagnostics[name]['negative_income_slots']+=D(v['income'])<0
                diagnostics[name]['negative_cfo_slots']+=D(v['cfo'])<0
    require(diagnostics==h.read(out/'score_diagnostic.json'),'Score diagnostic mismatch')
    _,_,prices,_,_=h.load_inputs(h.read(h.HERE/'policy.json'))
    verified=[]; all_summary={}
    for cost in protocol['cost_scenarios']:
        for name in NAMES:
            label=cost+'__'+name; folder=out/label
            saved=h.read(folder/'events_and_snapshot.json'); snap=saved['snapshot']; events=saved['events']
            require(all(snap['policy'][k]==v for k,v in protocol['cost_scenarios'][cost].items()),'Wrong cost policy')
            require(snap['policy']['orders_enabled'] is False,'Order flag')
            restored=MergerLedger.restore(snap['policy'],events,snap)
            curve=h.read(folder/'daily_curve.json')
            audit=h.audit_prices_and_chain(snap['policy'],events,snap,curve,prices)
            summary=h.read(folder/'summary.json'); all_summary[(cost,name)]=summary
            require(summary['net_nav']==h.metrics([r['nav'] for r in curve],'100000'),'Return/drawdown mismatch')
            require(summary['nav_less_exit_fee']==h.metrics([r['nav_less_exit_fee_reserve'] for r in curve],'100000'),'Exit fee reserve mismatch')
            require(summary['merger_claim_full_haircut_fixed_trades']==h.metrics([
                str(D(r['nav'])-D(r['receivables']['cash_merger_gross'])) for r in curve],'100000'),'Claim sensitivity mismatch')
            require(summary['fees']==audit['total_fees'] and summary['slippage']==audit['modeled_slippage_usd'],'Costs mismatch')
            start=D('100000')
            for year in ('2023','2024','2025','2026'):
                end=D([r for r in curve if r['date'].startswith(year)][-1]['nav'])
                require(D(summary['annual_returns'][year])==end/start-1,'Annual return mismatch')
                start=end
            targets={e['decision_session']:e for e in events if e['kind']=='target'}
            require(set(targets)==set(decisions),'Target coverage')
            for day,e in targets.items():
                require(e['weights']==decisions[day]['weights'][name],'Saved ledger target mismatch')
                require(h.read(e['source_path'])['decision']==decisions[day],'Source target mismatch')
                next_day=h.calendar().index[h.calendar().index.get_loc(h.pd.Timestamp(day))+1]
                require(h.pd.Timestamp(e['execute_at'])==h.calendar().loc[next_day,'open'],'Next-open mismatch')
                require(h.pd.Timestamp(e['signal_at'])<h.pd.Timestamp(e['known_at'])<h.pd.Timestamp(e['execute_at']),'Decision chronology')
            contribution={s:D(0) for s in snap['positions']}
            for e in events:
                if e['kind']=='fill':
                    order=snap['orders'][e['order_id']]['request']; value=D(e['price'])*D(e['quantity'])
                    fee=max(D(snap['policy']['minimum_fee']),value*D(snap['policy']['fee_bps'])/10000)
                    contribution[order['symbol']]+=(value if order['side']=='sell' else -value)-fee
            for s,q in restored.positions.items():
                if q: contribution[s]+=q*restored.marks[s]
            for r in restored.receivables.values():
                if r['kind']=='cash_merger_gross':
                    require(r['spendable'] is False and r['due_at'] is None,'Merger payment assumed')
                    contribution[r['symbol']]+=r['amount']
            require(contribution=={s:D(v) for s,v in summary['net_contribution_by_symbol'].items()},'Contribution mismatch')
            require(abs(sum(contribution.values())-(restored.equity()-D('100000')))<D('1e-20'),'Contribution total mismatch')
            if cost=='base' and name in NAMES[1:]:
                legacy='negaccr_equal_weight' if name==NAMES[1] else 'matched_target_gross_equal_weight'
                require(curve==h.read(h.HERE/'historical_execution_20261105_v1'/legacy/'daily_curve.json'),'Historical baseline replay not identical')
            row={'account':label,'events':len(events),'fills':len(snap['fills']),'daily_navs':len(curve),
                 'restore':'PASS','independent_arithmetic':audit['arithmetic_audit'],
                 'artifacts':{p.name:h.sha(p) for p in folder.glob('*.json')}}
            verified.append(row); print(label+' verified',flush=True)
    classifications={}
    for cost in protocol['cost_scenarios']:
        new=all_summary[(cost,NAMES[0])]; checks={}
        for name in NAMES[1:]:
            control=all_summary[(cost,name)]
            checks[name]={'net_return_higher':D(new['net_nav']['return'])>D(control['net_nav']['return']),
                'drawdown_no_larger':D(new['net_nav']['max_close_drawdown'])<=D(control['net_nav']['max_close_drawdown']),
                'calendar_blocks_outperformed':sum(D(new['annual_returns'][y])>D(control['annual_returns'][y]) for y in new['annual_returns'])}
        both=sum(all(D(new['annual_returns'][y])>D(all_summary[(cost,n)]['annual_returns'][y]) for n in NAMES[1:]) for y in new['annual_returns'])
        classifications[cost]={'comparisons':checks,'blocks_beating_both':both}
    improved=lambda n: all(c['comparisons'][n]['net_return_higher'] and c['comparisons'][n]['drawdown_no_larger'] for c in classifications.values())
    both=improved(NAMES[1]) and improved(NAMES[2])
    next_stage=both and all(c['blocks_beating_both']>=3 for c in classifications.values())
    result={'verified_at_utc':datetime.now(timezone.utc).isoformat(),'status':'PASS_WITH_DECLARED_SCENARIO_LIMITS',
        'protocol_sha256':seal['protocol_sha256'],'implementation_seal_sha256':h.sha(out/'implementation_seal.json'),
        'known_scores_checked':score_count,'unknowns_preserved':unknown,'paired_decisions':len(decisions),
        'accounts':verified,'comparisons':classifications,'improved_over_original':improved(NAMES[1]),
        'improved_over_equal_weight':improved(NAMES[2]),'research_next_stage_criterion_passed':next_stage,
        'decision':'RESEARCH_NEXT_STAGE_ELIGIBLE' if next_stage else 'RETAIN_RESULT_DO_NOT_PROMOTE',
        'independent_oos_verified':False,'orders_enabled':False,'production_eligible':False,
        'paper_admission_changed':False}
    immutable_json(out/'verification.json',result)
    print(__import__('json').dumps({k:v for k,v in result.items() if k!='accounts'}),flush=True)


if __name__=='__main__':
    verify()
