"""Native macro-input admission; no accounts, stock forecasts or synthetic NAV."""
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from common import HERE, ROOT, read, save, sha
from backtest.loaders.cboe_vix import cboe_vix_session_inputs
from backtest.loaders.monthly_variance_gap import monthly_variance_gap_inputs


def main():
    assert not (HERE/'prepared.json').exists()
    p = read(HERE/'protocol.json')
    tests = read(HERE/'test_receipt.json')
    assert tests['actual_exit_code'] == 0
    assert tests['counts']['failures'] == tests['counts']['errors'] == tests['counts']['skipped'] == 0
    for path, digest in tests['owner_sha256'].items():
        assert sha(path) == digest
    for spec in p['inputs'].values():
        assert sha(spec['path']) == spec['sha256']
    for path, digest in p['original14financial_files_exact'].items():
        assert sha(path) == digest
    owners = [ROOT/name for name in [
        'agent/backtest/loaders/cboe_vix.py', 'agent/backtest/loaders/monthly_variance_gap.py',
        'agent/backtest/loaders/monthly_variance_gap.md', 'agent/tests/test_monthly_variance_gap.py',
        'agent/src/skills/macro-analysis/SKILL.md', 'agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += [Path(q) for q in tests['owner_sha256']]
    owners += [HERE/name for name in ['prepare.py', 'common.py', 'protocol.json', 'test_receipt.json',
        'source_metadata.json', 'source_handoff.json', 'source_receipts.json', 'native_document_readback.json']]
    save(HERE/'input_implementation_freeze.json', dict(
        frozen_at=datetime.now(timezone.utc).isoformat(), before_actual_new_macro_states=True,
        owners={str(q):sha(q) for q in owners}, inputs=p['inputs']))
    out = HERE/'runtime'
    out.mkdir(exist_ok=False)
    cal = xcals.get_calendar('XNYS', start='2019-12-01', end='2026-10-31')
    sessions = cal.sessions_in_range('2020-01-02','2026-09-30')
    execution_sessions = cal.sessions_in_range(p['account']['start'],p['account']['end'])
    assert len(sessions) == 1695 and len(execution_sessions) == 877
    original = pd.read_csv(Path(p['baseline_runs']['standard'])/'artifacts/equity.csv',
                           index_col=0, parse_dates=True, float_precision='round_trip')
    assert original.index.equals(execution_sessions)
    raw_spy = pd.read_csv(p['inputs']['spy_close_csv']['path'], usecols=['date','close'],
                          index_col=0, parse_dates=True, float_precision='round_trip')
    assert raw_spy.index.is_unique and raw_spy.index.is_monotonic_increasing
    spy = raw_spy.close.reindex(sessions)
    vix = cboe_vix_session_inputs(Path(p['inputs']['vix_csv']['path']).read_bytes(), sessions,
                                 source_sha256=p['inputs']['vix_csv']['sha256'])
    executions = pd.DatetimeIndex(sorted(p['budget_by_execution']))
    decisions = pd.DatetimeIndex([p['budget_by_execution'][str(d.date())][0] for d in executions])
    states = monthly_variance_gap_inputs(spy, vix['data'], decisions, execution_sessions)
    assert states.index.equals(executions) and len(states) == 42
    states.to_csv(out/'monthly_states.csv')
    vix['data'].to_csv(out/'native_vix_source.csv')
    spy.to_frame('close').to_csv(out/'native_spy_quote_close.csv')
    save(out/'vix_source_audit.json', vix['audit'])
    known = states.observation_known.eq(True)
    assert (states.loc[known,'joint_available_at'] < states.loc[known,'execution_at']).all()
    budgets = pd.Series(np.nan,index=states.index,dtype=float)
    budgets.loc[known] = np.where(states.loc[known,'variance_gap'] > 0, 1., .5)
    schedules = {'full':{}, 'variance_gap':{}}
    for execution, row in states.iterrows():
        day = str(execution.date())
        decision = str(pd.Timestamp(row['decision']).date())
        schedules['full'][day] = [decision,1.]
        schedules['variance_gap'][day] = [decision,float(budgets.loc[execution]) if known.loc[execution] else None]
    save(out/'exposure_schedules.json', schedules)
    probes = []
    # Fix three source-clock checkpoints in advance; do not inspect account returns.
    for cutoff in ['2023-03-31','2024-12-31','2026-08-31']:
        requested = decisions[decisions <= cutoff]
        last_execution = cal.next_session(pd.Timestamp(cutoff))
        run_days = execution_sessions[execution_sessions <= last_execution]
        changed_spy = spy.copy()
        changed_spy.loc[changed_spy.index > cutoff] *= 1.173
        changed_vix = vix['data'].copy()
        for key in ['vix_open','vix_high','vix_low','vix_close']:
            changed_vix.loc[changed_vix.index > cutoff,key] *= 1.137
        future = monthly_variance_gap_inputs(changed_spy,changed_vix,requested,run_days)
        prefix = monthly_variance_gap_inputs(spy.loc[:cutoff],vix['data'].loc[:cutoff],requested,run_days)
        expected = states.loc[future.index]
        pd.testing.assert_frame_equal(expected,future,check_exact=True)
        pd.testing.assert_frame_equal(expected,prefix,check_exact=True)
        probes.append(dict(cutoff=cutoff, monthly_rows=len(expected),
                           actual_future_perturbation_exact=True, actual_prefix_exact=True))
    save(out/'causal_probes.json', dict(probes=probes,actual_native_loader_calls=7))
    positive = int((known & states.variance_gap.gt(0)).sum())
    nonpositive = int((known & states.variance_gap.le(0)).sum())
    admitted = bool(int(known.sum()) == 42 and positive >= 1 and nonpositive >= 1)
    save(HERE/'prepared.json', dict(status='native_input_preparation_complete',
        input_admitted=admitted, decisions=42, known_decisions=int(known.sum()),
        positive_months=positive, nonpositive_months=nonpositive,
        unknown_decisions=int((~known).sum()), schedules_path=str(out/'exposure_schedules.json'),
        schedules_sha256=sha(out/'exposure_schedules.json'), states_path=str(out/'monthly_states.csv'),
        states_sha256=sha(out/'monthly_states.csv'), new_Registry=0,new_FA=0,
        actual_accounts=0,actual_benches=0,goal_complete=False,
        historical_first_seen_certified=False, daily_SPY_proxy_not_original_high_frequency_VRP=True))
    for path,digest in read(HERE/'input_implementation_freeze.json')['owners'].items():
        assert sha(path) == digest
    print('VARIANCE_GAP_INPUT_TERMINAL',int(known.sum()),positive,nonpositive,'admitted',admitted,flush=True)


if __name__ == '__main__':
    main()
