"""Run four real native accounts under a pre-frozen economic contract."""
from datetime import datetime, timezone
from dataclasses import asdict
from pathlib import Path
import ast, json, os, re, shutil, sqlite3, time, traceback
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / 'native_results.json').exists()
    p = read(HERE / 'protocol.json')
    tests = read(HERE / 'test_receipt.json')
    assert tests['actual_exit_code'] == 0 and tests['failed'] == tests['errors'] == tests['skipped'] == 0
    assert read(HERE / 'preflight_results.json')['status'] == 'passed'
    assert read(HERE / 'independent_source_audit_preaccount.json')['status'] == 'passed'
    for path, digest in tests['owner_sha256'].items():
        assert sha(path) == digest, path
    for row in p['inputs'].values():
        assert sha(row['path']) == row['sha256']
    for path, digest in p['original14financial_files_exact'].items():
        assert sha(path) == digest
    inputs = read(ROOT / 'agent/research/us_momrev_bridge_native_20261113_v2/runtime/inputs_recent/prepared.json')['markets']['US']['input_hashes']
    for path, digest in inputs.items():
        assert sha(path) == digest, path
    files = list((ROOT / 'agent/backtest/engines').glob('*.py'))
    files += list((ROOT / 'agent/src/strategy_store').rglob('*.py'))
    files += [ROOT / part for part in [
        'agent/backtest/loaders/local_loader.py', 'agent/backtest/loaders/hrp_inputs.py',
        'agent/backtest/loaders/anticor_inputs.py', 'agent/src/quantlib/anticor_allocation.py',
        'agent/backtest/loaders/anticor_inputs.md', 'agent/src/quantlib/anticor_allocation.md',
        'agent/src/tools/backtest_tool.py', 'agent/src/tools/autopilot_tool.py',
        'agent/src/tools/hypothesis_tool.py', 'agent/src/tools/sdm_register_tool.py',
        'agent/src/tools/sdm_status_tool.py', 'agent/src/skills/strategy-dev-manager/SKILL.md',
        'agent/src/skills/factor-research/SKILL.md', 'agent/tests/test_anticor_allocation.py',
        'agent/tests/test_anticor_inputs.py',
        'agent/src/quantlib/anticor_stable_allocation.py', 'agent/src/quantlib/anticor_stable_allocation.md',
        'agent/tests/test_anticor_stable_allocation.py', 'agent/backtest/runner.py', 'agent/src/core/runner.py']]
    files += [HERE / name for name in ['run_native.py', 'signal_engine.py', 'protocol.json',
              'preflight.py', 'preflight_results.json', 'test_receipt.json', 'common.py',
              'independent_source_audit.py', 'independent_source_audit_preaccount.json',
              'protocol_interpretation.json', 'source_metadata.json', 'native_document_readback.json',
              'independent_cash_audit.py', 'audit_script_provenance.json']]
    owners = {str(q): sha(q) for q in files}
    save(HERE / 'implementation_freeze.json', dict(
        frozen_at=datetime.now(timezone.utc).isoformat(), before_new_native_accounts=True,
        owners=owners, inputs=inputs,
        risk_inputs={r['path']: r['sha256'] for r in p['inputs'].values()}))
    out = HERE / 'runtime/accounts'
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out), VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),
        VIBE_TRADING_DATA_CACHE='false', MPLCONFIGDIR=str(out / 'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    store = get_store()
    assert store.db_path.resolve() == (out / 'strategy_store.db').resolve()
    template = (HERE / 'signal_engine.py').read_text()
    receipts, results, links, immutable = [], [], [], {}
    for parent in p['baseline_runs'].values():
        for file in (Path(parent) / 'artifacts').glob('ohlcv_*.csv'):
            immutable[sha(file)] = file

    def call(tool, **kwargs):
        response = json.loads(tool.execute(**kwargs))
        receipts.append(dict(tool=tool.name, arguments=kwargs, result=response))
        save(out / 'tool_receipts.json', receipts)
        assert response['status'] == 'ok', response
        return response

    for policy in p['policies']:
        for cost in p['costs']:
            assert shutil.disk_usage(HERE).free > p['resources']['minimum_free_bytes']
            start = time.monotonic()
            key = policy + '_' + cost
            parent = Path(p['baseline_runs'][cost])
            row = dict(key=key, policy=policy, cost=cost, complete=False, actual_initial_benches=0)
            artifact = None
            print('START_NATIVE_ANTICOR', key, flush=True)
            try:
                h = call(CreateHypothesisTool(), title=HERE.name+'_'+key, status='testing',
                    universe='equity_us', thesis='Frozen GitPython30 anti-correlation transfer allocation on actual monthly selected stocks',
                    signal_definition=json.dumps(p['method']), data_sources=['local'],
                    skills=['strategy-dev-manager'], invalidation_notes=p['no_rescue'])
                hid = h['hypothesis']['hypothesis_id']
                row['hypothesis_id'] = hid
                generated = call(GenerateBacktestConfigTool(), hypothesis_id=hid,
                                 start_date=p['account']['start'], end_date=p['account']['end'])
                run = Path(generated['run_dir'])
                row['run_dir'] = str(run)
                call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                if policy == 'baseline':
                    code = (parent / 'code/signal_engine.py').read_text()
                else:
                    code = template
                    replacements = dict(EXPOSURE_BY_EXECUTION=p['budget_by_execution'],
                        RISK_PRICE_PATH=p['inputs']['price']['path'], RISK_PRICE_SHA256=p['inputs']['price']['sha256'],
                        RISK_EVENT_PATH=p['inputs']['blocked']['path'], RISK_EVENT_SHA256=p['inputs']['blocked']['sha256'])
                    for name, value in replacements.items():
                        code = re.sub(rf'(?m)^{name} = .+$', f'{name} = {value!r}', code)
                ast.parse(code)
                signal = run / 'code/signal_engine.py'
                signal.write_text(code)
                artifact = call(SdmRegisterTool(), artifact_type='strategy', name=HERE.name+'_'+key,
                    hypothesis_id=hid, universe='equity_us', source_url=p['source_url'],
                    signal_engine_path=str(signal), signal_definition=p['adaptation'],
                    entry_rules='Original actual-funded Top10/drop1,prior completed monthly close,nextopen',
                    exit_rules='Original monthly rebalance and native actions/terminal liquidation',
                    position_sizing='Originalbudget times source recursive nonnegative weights,sum1;no pricedrift or renormalization',
                    intended_use='Frozen native historical research only', limitations=';'.join(p['limits']))['artifact']
                row['artifact_id'] = artifact['id']
                cfg = dict(read(parent / 'config.json'), artifact_id=artifact['id'], bench_type='initial')
                if policy == 'anticor':
                    cfg['research_selector_state_trace'] = True
                save(run / 'config.json', cfg)
                shutil.copyfile(parent / 'data_bridge.yaml', run / 'data_bridge.yaml')
                os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG'] = str(run / 'data_bridge.yaml')
                response = json.loads(run_backtest(str(run)))
                save(run / 'backtest_tool_receipt.json', response)
                benches = [asdict(b) for b in store.get_bench_history(artifact['id'])]
                save(run / 'bench_readback.json', benches)
                row.update(native_status=response.get('status'), native_error=response.get('error'),
                           actual_initial_benches=len(benches), bench_record=response.get('bench_record'))
                if response.get('status') == 'ok':
                    assert response['bench_record']['status'] == 'recorded' and len(benches) == 1
                    call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run),
                         notes='Actual native ANTICOR allocation;monthly/membership/source limits retained')
                    eq = pd.read_csv(run / 'artifacts/equity.csv', index_col=0, parse_dates=True,
                                     float_precision='round_trip')
                    assert len(eq) == 877 and str(eq.index[0].date()) == '2023-04-03' and str(eq.index[-1].date()) == '2026-09-30'
                    nav = np.r_[10000., eq.equity.to_numpy()]
                    cagr = float((nav[-1]/10000.)**(365.25/(eq.index[-1]-eq.index[0]).days)-1)
                    dd = float((nav/np.maximum.accumulate(nav)-1).min())
                    row.update(complete=True, calendar_cagr=cagr, max_drawdown=dd,
                               meets_50_25=bool(cagr >= .5 and dd >= -.25))
                else:
                    assert not benches
                    row.update(calendar_cagr=None, max_drawdown=None, full_window_result='UNKNOWN')
                for file in (run / 'artifacts').glob('ohlcv_*.csv'):
                    digest = sha(file)
                    prior = immutable.get(digest)
                    if prior is not None:
                        assert file.read_bytes() == prior.read_bytes()
                        temp = file.with_suffix('.dedup')
                        os.link(prior, temp)
                        os.replace(temp, file)
                        links.append(dict(path=str(file), source=str(prior), sha256=digest))
                    else:
                        immutable[digest] = file
            except Exception as error:
                row.update(error=repr(error), traceback=traceback.format_exc(), full_window_result='UNKNOWN_native_or_validation_failure')
            finally:
                if artifact is not None:
                    call(SdmStatusTool(), action='disable', artifact_id=artifact['id'],
                         reason='Frozen research only;source and account audit required,not deployment')
                row['elapsed_seconds'] = time.monotonic()-start
                results.append(row)
                save(HERE / 'native_progress.json', results)
                save(HERE / 'storage_links.json', links)
                print('DONE_NATIVE_ANTICOR', key, row.get('native_status'), row.get('calendar_cagr'), row.get('max_drawdown'), flush=True)
            if policy == 'baseline':
                assert row['complete'], 'Unchanged original baseline must complete first'
                for name, digest in p['original_financial_hashes'][cost].items():
                    assert sha(Path(row['run_dir']) / name) == digest
    for path, digest in owners.items():
        assert sha(path) == digest, path
    for path, digest in p['original14financial_files_exact'].items():
        assert sha(path) == digest
    with sqlite3.connect((out / 'strategy_store.db').as_uri()+'?mode=ro', uri=True) as db:
        counts = dict(artifacts=db.execute('SELECT count(*) FROM artifacts').fetchone()[0],
                      disabled=db.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0],
                      benches=db.execute('SELECT count(*) FROM bench_history').fetchone()[0])
    assert len(results) == counts['artifacts'] == counts['disabled'] == 4
    assert counts['benches'] == sum(r['actual_initial_benches'] for r in results)
    save(HERE / 'native_results.json', dict(status='four_attempts_terminal', accounts=results,
         attempts=4, completed_accounts=sum(r['complete'] for r in results),
         actual_initial_benches=counts['benches'], counts=counts,
         new_Registry=0, new_FA=0, goal_complete=False, independent_OOS=False))
    print('NATIVE_ANTICOR_COHORT_TERMINAL', counts, flush=True)


if __name__ == '__main__':
    main()
