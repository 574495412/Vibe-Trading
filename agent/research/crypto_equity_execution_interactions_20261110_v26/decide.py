"""Evaluate all fixed interaction cells and retain every failed original metric."""
from common import HERE,read,save
p=read(HERE/'protocol.json');new=read(HERE/'verified_accounts.json');family=p['corrected_parent_accounts']+[r for r in new if r['policy'] in {'adx_feasible','adx_feasible_buffer'}]
by={(r['window'],r['cost'],r['tax'],r['policy']):r for r in family}
assert len(by)==len(family)==108


def compare(c):
    tag={k:c[k] for k in ['window','cost','tax','policy']};key=tuple(c[k] for k in ['window','cost','tax']);b=by[*key,'off'];m=by[*key,'benchmark']
    if not all(r['complete'] for r in [c,b,m]):return {**tag,'status':'UNKNOWN','campaign_status':'UNKNOWN','monthly_status':'UNKNOWN'}
    others=[r for r in family if all(r[k]==c[k] for k in ['window','cost','tax']) and r['policy']!=c['policy']]
    assert len(others)==8
    complete=all(r['complete'] for r in others);cs,bs=[r['campaign_audit']['stats'] for r in [c,b]]
    evidence=all(s['campaign_evidence_complete']==1 and s['open_campaign_count']==0 and s['campaign_unclassified_trade_count']==0 and s['closed_campaign_count']>0 for s in [cs,bs])
    gates={'positive_profit':c['absolute_profit']>0,'cagr_above_off':c['calendar_cagr']>b['calendar_cagr'],'profit_above_off':c['absolute_profit']>b['absolute_profit'],
        'cagr_above_2800':c['calendar_cagr']>m['calendar_cagr'],'cagr_above_all_other_corrected_fixed_cells':all(c['calendar_cagr']>r['calendar_cagr'] for r in others if r['complete']),
        'drawdown_at_most35pct':c['max_drawdown']>=-.35,'at_least24months':c['monthly_nav_win']['all_months']>=24}
    quality={'native_skill_sharpe_above0_5':c['sharpe']>.5,'native_skill_drawdown_less30pct':c['max_drawdown']>-.3}
    win=evidence and cs['net_campaign_win_rate']>bs['net_campaign_win_rate'];month=c['monthly_nav_win']['win_rate']>b['monthly_nav_win']['win_rate']
    def verdict(metric):
        if not all(gates.values()) or not all(quality.values()) or (evidence and not metric):return 'REJECT'
        return 'PASS' if complete and evidence else 'UNKNOWN'
    return {**tag,'status':'COMPLETE','economic_gates':gates,'native_skill_quality_checks':quality,'all_other_fixed_evidence_complete':complete,
        'campaign_evidence_complete':evidence,'campaign_status':verdict(win),'monthly_status':verdict(month),
        'pairwise_return_and_campaign_win':'PASS' if gates['cagr_above_off'] and gates['profit_above_off'] and win else 'REJECT' if evidence else 'UNKNOWN',
        'candidate_cagr':c['calendar_cagr'],'base_cagr':b['calendar_cagr'],'candidate_profit':c['absolute_profit'],'base_profit':b['absolute_profit'],
        'candidate_campaign_win':cs['net_campaign_win_rate'],'base_campaign_win':bs['net_campaign_win_rate'],'candidate_campaign_count':cs['closed_campaign_count'],'base_campaign_count':bs['closed_campaign_count'],
        'candidate_positive_months':c['monthly_nav_win']['winning_months'],'base_positive_months':b['monthly_nav_win']['winning_months'],'months':c['monthly_nav_win']['all_months']}


def summarize(method):
    cases=[compare(r) for r in family if r['policy']==method];assert len(cases)==12
    def status(field):return 'REJECT_KNOWN_NECESSARY_GATE' if any(r[field]=='REJECT' for r in cases) else 'HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING' if all(r[field]=='PASS' for r in cases) else 'UNKNOWN'
    return {'method':method,'case_count':12,'paired_improvement_cases':sum(c.get('pairwise_return_and_campaign_win')=='PASS' for c in cases),
        'campaign_pass_cases':sum(c['campaign_status']=='PASS' for c in cases),'monthly_pass_cases':sum(c['monthly_status']=='PASS' for c in cases),
        'campaign_gate':status('campaign_status'),'monthly_gate':status('monthly_status'),'cases':cases}
all_decisions=[summarize(method) for method in p['mechanism_matrix'] if method!='off']
interactions=[];matrix=p['mechanism_matrix'];reverse={tuple(v):k for k,v in matrix.items()}
for axis,name in enumerate(p['matrix_columns']):
    for off,vector in matrix.items():
        if vector[axis]:continue
        v=vector.copy();v[axis]=1;on=reverse[tuple(v)]
        for window in ['full','replay']:
            for cost in ['standard','stress']:
                for tax in [0.,.1,.2]:
                    a,b=by[window,cost,tax,on],by[window,cost,tax,off];complete=a['complete'] and b['complete']
                    interactions.append({'mechanism':name,'on_policy':on,'off_policy':off,'window':window,'cost':cost,'tax':tax,'complete':complete,
                        'calendar_cagr_delta':a['calendar_cagr']-b['calendar_cagr'] if complete else None,'absolute_profit_delta':a['absolute_profit']-b['absolute_profit'] if complete else None,
                        'campaign_win_delta':a['campaign_audit']['stats']['net_campaign_win_rate']-b['campaign_audit']['stats']['net_campaign_win_rate'] if complete else None})
assert len(interactions)==144
save(HERE/'interaction_attribution.json',{'paired_mechanism_differences':interactions,'paired_cases':144,'no_fitted_switch_or_parameter_optimization':True,'differences_are_overlapping_observed_history_not_independent_samples':True})
save(HERE/'family_accounts.json',family)
save(HERE/'decisions.json',{'new_methods':[g for g in all_decisions if g['method'] in {'adx_feasible','adx_feasible_buffer'}],'entire_fixed_family':all_decisions,
    'full_matrix_complete':all(r['complete'] for r in family),'unique_fixed_core_accounts':96,'unique_benchmark_accounts':12,'new_native_runs':26,
    'old_decisions_preserved_not_rewritten':True,'original_price_campaign_metric_retained':True,'user_metric_clarification':'Pending optional reply; no alternative metric substituted',
    'goal_achieved':False,'independent_oos':False,'deployment_qualified':False,'all_new_artifacts_disabled':True,'new_US_runs':0,'new_factor_calls':0,'new_factors':0,'prior_factor_stability_failures_retained':8,
    'orders':0,'services_changed':0})
print([(g['method'],g['paired_improvement_cases'],g['campaign_pass_cases'],g['monthly_pass_cases'],g['campaign_gate']) for g in all_decisions])
