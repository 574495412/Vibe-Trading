"""Freeze component-only stock-basket test before new states or accounts."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'protocol.json').exists()
    source=read(HERE/'source_pin.json');monthly=read(HERE.parent/'fomc_cycle_source_native_20261114_v1/prepared.json')['monthly']
    a=read(HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/accounts_v1/accounts.json')
    bases={cost:next(r['run_dir']for r in a if r['key']==f'recent_monthly_baseline_{cost}_zero')for cost in ['standard','stress']}
    files=[HERE/'source_pin.json',HERE/'source_receipts.json',HERE/'references/strategy.py',HERE/'references/README.md',HERE/'references/VIX_History.csv',HERE/'references/VIX3M_History.csv']
    for run in bases.values():files += [Path(run)/'config.json',Path(run)/'data_bridge.yaml',Path(run)/'code/signal_engine.py']
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_native_term_states_and_all_new_accounts=True,source_commit=source['commit'],source_quality=source['source_quality'],source_license=source['license'],
        rule='VIX3M(previousXNYSclose)/VIX(previousXNYSclose)>1.0,strict equalityOFF;both exact preceding observations required',
        timing='Macro available17:15NY previoussession,known before actual currentXNYSopen;original stockranking from prior completed monthlyclose,nextopen native execution',
        clock_clarification='Initial capture plan suggested an extra close cutoff. Owning vix_inputs_at_open and selector-from-state support known-before-open inputs;use that existing native interface. Frozen now before any derived term states or economics;do not use source synthetic priorclose fill',
        unknown='Any missing/invalid preceding index observation rejects entire new account cohort before dispatch;no old observation/zero/flat fallback',
        source_differences=['Only threshold gate extracted;sourceSPY10%RVtarget/2xcap/1bpsyntheticclose-return engine not used','Original native fixedUS495 plus8execution successors,monthlyTop10/drop1 selection,whole cash/no leverage and all dividends excluded retained','Native nextopen funded-state sizing;source code not copied/imported/executed','Public reference small/unvalidated,not original mature strategy or replication;source results not accepted evidence','Current Cboe captures and modeled17:15clock do not certify historical firstseen/vintage'],
        policies={'calendar_adaptive':'Original adaptive budget A on same monthly+termflip calendar','gate_adaptive':'A*stricttermgate on same calendar','calendar_full':'Unlevered1.0gross on same calendar,fixed budget control','gate_full':'1.0*stricttermgate on same calendar,fixed budget timing'},
        monthly=monthly,baseline_runs=bases,costs=['standard','stress'],
        financial_contract=dict(capital=10000,start='2023-04-03',end='2026-09-30',commission=.003,minimum_fee=1.,slippage=.001,stress='all2x',whole_shares=True,leverage=1,cash_dividends='all_excluded',settlement='originalnative'),
        control='Original2monthly accounts reused as reference;8newactualaccounts planned. Same expanded calendar comparisons isolate budget/timing;do not conflate1.0gross with adaptiveA or claim no difference in realizedrisk',
        allocation='Only original42monthlies change stockranks;nonmonthlyresizes preserve actualfunded openingnotionalproportions;flat reentry latestknown monthlyTop10/drop1',
        target=dict(net_calendar_cagr_min=.5,max_drawdown_max=.25),no_rescue='No threshold/sign/window/weights/missing/fill/cost or holding changes after outcomes;retain failure/UNKNOWN',
        input_hashes={str(x):sha(x)for x in files},new_factor_analysis_calls=0,new_Registry_definitions=0,common_macro_state_not_crosssectional_IC=True,goal_complete=False)
    save(HERE/'protocol.json',p);print('VIX_TERM_NATIVE_PROTOCOL_FROZEN',sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
