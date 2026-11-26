"""Actual native benches, frozen controls, independent ledger/target readback."""
from pathlib import Path
import json
import os
import sqlite3
import sys
import pandas as pd
from common import HERE, ROOT, read, save, sha

def main():
    out = HERE / 'runtime/accounts_v1'
    prep = read(HERE / 'runtime/inputs_v1/prepared.json')
    batch = read(out / 'batch_manifest.json')
    for path, digest in {**prep['source_and_input_hashes'], **batch['source_hashes']}.items():
        assert sha(path) == digest, path
    for path, digest in prep['markets']['US']['input_hashes'].items():
        assert sha(path) == digest
    protocol = read(HERE / 'protocol.json')
    assert sha(HERE / 'protocol.json') == prep['protocol_sha256']
    rows = read(out / 'accounts.json')
    audits = read(out / 'per_account_audits.json')
    assert len(rows) == 16
    expected = {(p,c,v) for p in protocol['markets']['US']['policies'] for c in protocol['costs'] for v in protocol['claim_scenarios']}
    assert {(r['policy'],r['cost'],r['claim']) for r in rows} == expected
    assert len(audits) == sum(r['status'] == 'ok' for r in rows)
    previous = read(HERE.parent / 'acceleration_filing_revalidation_20261111_v1/runtime/accounts_v1/accounts.json')
    comparisons, financial_paths = [], []
    controls = {'legacy_combined': 'combined', 'acceleration': 'acceleration', 'benchmark': 'benchmark'}
    successful = []
    db = sqlite3.connect((out / 'strategy_store.db').as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    for row in rows:
        run = Path(row['run_dir'])
        state = read(run / 'state.json')['status']
        receipt = read(run / 'backtest_tool_receipt.json')
        benches = db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchall()
        assert db.execute('select status from artifacts where id=?',[row['artifact_id']]).fetchone()['status'] == 'disabled'
        if row['status'] != 'ok':
            assert state == 'failed' and not benches
            continue
        audit = next(r for r in audits if r['key'] == row['key'])
        assert audit['complete'] and audit['selection_sessions'] == 42 and audit['maximum_elective_replacements'] <= 1
        assert state == 'success' and receipt['bench_record']['status'] == 'recorded'
        assert len(benches) == 1 and benches[0]['run_dir'] == str(run)
        cfg = read(run / 'config.json')
        assert cfg['us_unknown_cash_claim_value'] == row['claim']
        for metric, field in [('annual_return','native_annual_return'),('max_drawdown','max_drawdown'),('sharpe','sharpe')]:
            assert abs(benches[0][metric] - audit[field]) < 2e-6
        names = ['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']
        if row['policy'] in controls:
            old, = [r for r in previous if r['policy'] == controls[row['policy']] and r['cost'] == row['cost'] and r['claim'] == row['claim']]
            for name in names:
                assert (run / 'artifacts' / name).read_bytes() == (Path(old['run_dir']) / 'artifacts' / name).read_bytes(), (row['key'], name)
            financial_paths.append({'key':row['key'],'old_run_dir':old['run_dir'],'six_financial_files_byte_exact':True})
        successful.append(audit)
    for cost in protocol['costs']:
        for claim in protocol['claim_scenarios']:
            cases = {r['policy']:r for r in successful if r['cost'] == cost and r['claim'] == claim}
            if set(cases) != set(protocol['markets']['US']['policies']):
                comparisons.append({'cost':cost,'claim':claim,'complete':False,'return_evidence':'UNKNOWN'})
                continue
            post, legacy = cases['post_combined'], cases['legacy_combined']
            criteria = {'above_legacy_CAGR':post['calendar_cagr'] > legacy['calendar_cagr'],
                        'drawdown_no_worse_than_legacy':post['max_drawdown'] >= legacy['max_drawdown'],
                        'above_price_arm_CAGR':post['calendar_cagr'] > cases['acceleration']['calendar_cagr'],
                        'above_SPY_CAGR':post['calendar_cagr'] > cases['benchmark']['calendar_cagr'],
                        'drawdown_within_35pct':post['max_drawdown'] >= -.35}
            comparisons.append({'cost':cost,'claim':claim,'complete':True,'criteria':criteria,'gate':all(criteria.values()),
                                'CAGR_increment_vs_legacy':post['calendar_cagr'] - legacy['calendar_cagr'],
                                'drawdown_improvement_vs_legacy':post['max_drawdown'] - legacy['max_drawdown']})
    diagnostics = read(HERE / 'screen_summary.json')['results']
    prediction = next(r['result'] for r in diagnostics if r['factor'] == 'post_combined' and r['split'] == 'all')
    # Native workflow registration is kept separate from activation.
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    lifecycle = []
    for row in read(out / 'factor_registration.json')['factors']:
        result = json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason='Event-window contrast; retain historical diagnostics without promotion'))
        assert result['status'] == 'ok'
        lifecycle.append(result)
    for row in rows:
        result = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes='Legacy centered versus post-only windows are distinct. Preserve failed new hypothesis and old historical reference; no independent OOS or production approval.'))
        assert result['status'] == 'ok'
    assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0] == 0
    output = {'accounts':successful,'failed_accounts':[r for r in rows if r['status']!='ok'],'attempts':len(rows),
              'actual_SQLite_benches':db.execute('select count(*) from bench_history').fetchone()[0],
              'disabled_artifacts':db.execute('select count(*) from artifacts').fetchone()[0],
              'old_control_parity':financial_paths,'comparisons':comparisons,
              'new_historical_economic_gate':all(r.get('gate',False) for r in comparisons),
              'new_full_pool_predictive_gate':prediction.get('ic_mean',0)>.03 and prediction.get('ir',0)>.5,
              'independent_oos':False,'production_eligible':False,'broader_goal_complete':False,
              'NAV_rows_audited':sum(r['equity_rows'] for r in successful),'fills_audited':sum(r['fill_count'] for r in successful),
              'target_cells_audited':sum(r['target_cells_checked'] for r in successful),
              'max_NAV_error':max(r['max_nav_error'] for r in successful),'max_cash_error':max(r['max_cash_error'] for r in successful),
              'orders_submitted':0,'services_changed':0}
    save(HERE / 'results.json',output)
    save(out / 'evaluation_receipts.json',{'factor_disables':lifecycle})
    print('VERIFIED',len(successful),'benches',output['actual_SQLite_benches'],'old_byte_exact_controls',len(financial_paths),'new_gate',output['new_historical_economic_gate'],flush=True)

if __name__ == '__main__':
    main()
