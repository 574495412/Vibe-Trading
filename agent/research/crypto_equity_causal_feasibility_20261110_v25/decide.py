"""Apply frozen economic/campaign/month gates to fixed corrected feasibility retests."""
from common import HERE,read,save
p=read(HERE/'protocol.json');rows=read(HERE/'verified_accounts.json');known=p['corrected_parent_accounts'];groups=[]
for method in ['feasible','feasible_buffer']:
    cases=[]
    for c in [r for r in rows if r['policy']==method]:
        matching=[r for r in known if all(r[k]==c[k] for k in ['window','cost','tax'])]
        b=next(r for r in matching if r['policy']=='off');m=next(r for r in matching if r['policy']=='benchmark')
        other=[r for r in rows if r['policy'] in {'feasible','feasible_buffer'} and r['policy']!=method and all(r[k]==c[k] for k in ['window','cost','tax'])]
        tag={k:c[k] for k in ['window','cost','tax']}
        if not all(r['complete'] for r in [c,b,m]):
            cases.append({**tag,'status':'UNKNOWN','campaign_status':'UNKNOWN','monthly_status':'UNKNOWN','component_comparison':'UNKNOWN'});continue
        cs,bs=[r['campaign_audit']['stats'] for r in [c,b]]
        evidence=all(s['campaign_evidence_complete']==1 and s['open_campaign_count']==0 and s['campaign_unclassified_trade_count']==0 and s['closed_campaign_count']>0 for s in [cs,bs])
        gates={'positive_profit':c['absolute_profit']>0,'cagr_above_off':c['calendar_cagr']>b['calendar_cagr'],'profit_above_off':c['absolute_profit']>b['absolute_profit'],
            'cagr_above_2800':c['calendar_cagr']>m['calendar_cagr'],'cagr_above_all_previously_corrected_known_cases':c['calendar_cagr']>max(r['calendar_cagr'] for r in matching if r['complete']),
            'cagr_above_other_current_fixed_policy':all(c['calendar_cagr']>r['calendar_cagr'] for r in other if r['complete']),
            'drawdown_at_most35pct':c['max_drawdown']>=-.35,'at_least24months':c['monthly_nav_win']['all_months']>=24}
        win=evidence and cs['net_campaign_win_rate']>bs['net_campaign_win_rate']; month=c['monthly_nav_win']['win_rate']>b['monthly_nav_win']['win_rate']
        native_quality={'sharpe_above0_5':c['sharpe']>.5,'drawdown_less30pct':c['max_drawdown']>-.3}
        paired=gates['cagr_above_off'] and gates['profit_above_off'] and win
        item={**tag,'status':'COMPLETE','economic_gates':gates,'native_skill_quality_checks':native_quality,'campaign_evidence_complete':evidence,
            'campaign_status':'PASS' if all(gates.values()) and win and all(native_quality.values()) else 'REJECT' if evidence else 'UNKNOWN',
            'monthly_status':'PASS' if all(gates.values()) and month and all(native_quality.values()) else 'REJECT',
            'pairwise_return_and_campaign_win':'PASS' if paired else 'REJECT','candidate_cagr':c['calendar_cagr'],'base_cagr':b['calendar_cagr'],
            'candidate_profit':c['absolute_profit'],'base_profit':b['absolute_profit'],'candidate_campaign_win':cs['net_campaign_win_rate'],'base_campaign_win':bs['net_campaign_win_rate'],
            'candidate_campaign_count':cs['closed_campaign_count'],'base_campaign_count':bs['closed_campaign_count'],
            'candidate_positive_months':c['monthly_nav_win']['winning_months'],'base_positive_months':b['monthly_nav_win']['winning_months'],'months':c['monthly_nav_win']['all_months']}
        cases.append(item)
    assert len(cases)==12
    groups.append({'method':method,'case_count':12,'paired_improvement_cases':sum(c.get('pairwise_return_and_campaign_win')=='PASS' for c in cases),
        'campaign_pass_cases':sum(c['campaign_status']=='PASS' for c in cases),'monthly_pass_cases':sum(c['monthly_status']=='PASS' for c in cases),
        'campaign_gate':'REJECT_KNOWN_NECESSARY_GATE' if any(c['campaign_status']=='REJECT' for c in cases) else 'UNKNOWN',
        'monthly_gate':'REJECT_KNOWN_NECESSARY_GATE' if any(c['monthly_status']=='REJECT' for c in cases) else 'UNKNOWN','cases':cases})
components=[]
for c in [r for r in rows if r['policy']=='feasible_buffer']:
    b=next(r for r in rows if r['policy']=='feasible' and all(r[k]==c[k] for k in ['window','cost','tax']))
    complete=c['complete'] and b['complete']
    components.append({**{k:c[k] for k in ['window','cost','tax']},'complete':complete,
        'buffer_component_cagr_delta':c['calendar_cagr']-b['calendar_cagr'] if complete else None,
        'buffer_component_profit_delta':c['absolute_profit']-b['absolute_profit'] if complete else None,
        'buffer_component_campaign_win_delta':c['campaign_audit']['stats']['net_campaign_win_rate']-b['campaign_audit']['stats']['net_campaign_win_rate'] if complete else None})
save(HERE/'decisions.json',{'methods':groups,'buffer_component_attribution':components,'goal_achieved':False,'independent_oos':False,'deployment_qualified':False,
    'old_failures_preserved':True,'all_new_artifacts_disabled':True,'US_new_backtests':0,'new_factors':0,'new_factor_analysis_calls':0,'prior_native_factor_calls_reused':8,'prior_stability_failures_retained':8,
    'orders':0,'services_changed':0,'all_legacy_frontier_superiority':'NOT_PROVEN: fixed corrected subset only, all different-contract old metrics preserved separately'})
print([(g['method'],g['paired_improvement_cases'],g['campaign_pass_cases'],g['monthly_pass_cases'],g['campaign_gate']) for g in groups])
