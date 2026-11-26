"""Freeze existing candidate and matched diagnostics; no new factor search."""
from common import HERE,ROOT,STUDIES,read,freeze,sha


def main():
    previous=read(STUDIES/'early_corporate_actions_native_20261111_v1/protocol.json')
    protocol={**previous,'version':HERE.name,
        'purpose':'Existing complete3-factor candidate on fixed2020 cohort; conditional publisher-reference native diagnostics and held-path-first native accounts',
        'user_priority':'Stop exhaustive dividend/action backfill; resolve only actual held events material to account conclusion',
        'frozen_before_new_diagnostics':True,'previous_outcomes_seen':True,
        'cohort':'All505 original2020Dec members retained; missing inputs remain missing',
        'history_policies':['disclosed_predecessor','security_epoch_reset'],
        'history_policy_contract':'Compare both without choosing from IC. Disclosed predecessor inherits publisher1:1 legal-history chain for APA and MYL/VTRS; reset keeps pre-conversion APA scores but restarts post-conversion history. Neither certifies CRSP permanent IDs.',
        'reference_contract':'Pinned publisher adjusted-close economic index; conditional vendor completeness, units and vintage. Virtual index cash0/split1 are index algebra, never certification that actual shareholder cash is0.',
        'filing_contract':'Cached original CIK indexes only; exact legacy4 surrounding closes, acceptance+1h, latest completed within90d. Missing filing uses existing price fallback, not invented zero filing.',
        'selection_lifecycle':'Retained-parent renames continue. Original terminal/merger members stop new selection at previously sourced first-missing session; no successor silently becomes a new member.',
        'prediction_contract':'24 nonoverlapping next-month labels, all/train/replay; preserve505 columns, censor incomplete interior or terminal crossing; no label masking in account scores',
        'predictive_gate':{'ic_mean_gt':0.03,'ir_gt':0.5,'positive_ratio_gt':0.55},
        'claim_scenarios':['zero'],'costs':['standard','stress'],
        'primary_account_history':'disclosed_predecessor',
        'account_scope':'4 existing policies x2 costs; native lifecycle. Unknown held actions fail rather than disappear; fix actual material failures only.',
        'limitations':previous['limitations']+['Conditional publisher reference and fixed2020 cohort are not independent OOS or certified PIT data','No full-universe dividend completion is required before trying native accounts; unresolved held events remain material failures'],
        'head':'915f2713e2d5476a26663c69f32c5a9a1d4bea64','production_eligible':False}
    inputs=[STUDIES/'us_pre2021_return_panel_20261111_v1/runtime/published_adjusted_close_candidates.csv',
        STUDIES/'us_pre2021_universe_inputs_20261111_v1/members.json',
        STUDIES/'us_pre2021_terminal_events_20261111_v1/event_book.json',
        STUDIES/'early_corporate_actions_native_20261111_v1/legacy_filing_inputs.py']
    protocol['frozen_input_hashes']={str(p):sha(p) for p in inputs}
    owners=[ROOT/'agent/src/factors/registry.py',ROOT/'agent/src/tools/factor_analysis_tool.py',ROOT/'agent/src/quantlib/combination.py']
    owners+=[ROOT/'agent/src/factors/zoo/core'/n for n in ['momentum_252_21.py','momentum_acceleration_231_21.py','filing_response_excess_return.py']]
    protocol['owner_hashes']={str(p):sha(p) for p in owners}
    freeze(HERE/'protocol.json',protocol)
    print('FROZEN full3-factor candidate;2 history sensitivities;no exhaustive action collection;8 primary accounts planned')


if __name__=='__main__':main()
