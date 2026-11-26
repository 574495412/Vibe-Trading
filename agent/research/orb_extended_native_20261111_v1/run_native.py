"""Frozen ORB strategy, extended data and old-period controls, native accounts."""
import ast
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from common import HERE, ROOT, PRIOR, read, save, sha

def main(monthly=False):
    plan = read(HERE / 'protocol.json')
    acquired = read(HERE / 'acquisition.json')
    if monthly:
        admission = read(HERE / 'monthly_admission.json')
        periods = ['control'] + [r['period'] for r in admission['months'] if r['admitted']]
    else:
        assert acquired['all_inputs_admitted'], 'Incomplete source grid: accounts not admitted'
        periods = ['control', 'extended']
    assert sha(PRIOR / 'orb_signal.py') == plan['signal_sha256']
    out = HERE / ('runtime/monthly_accounts_v1' if monthly else 'runtime/accounts_v1')
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out), VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE.parent), VIBE_TRADING_DATA_CACHE='false', MPLCONFIGDIR=str(out / 'matplotlib'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    import yaml
    import exchange_calendars as xcals
    assert get_store().db_path.resolve() == (out / 'strategy_store.db').resolve()
    receipts = []
    accounts = []
    source_files = ['agent/backtest/engines/base.py', 'agent/backtest/engines/us_cash_account.py', 'agent/backtest/engines/global_equity.py', 'agent/backtest/engines/known_cash_merger.py', 'agent/backtest/loaders/local_loader.py']
    source_files += ['agent/backtest/engines/contingent_merger.py', 'agent/backtest/engines/timed_dividends.py', 'agent/backtest/runner.py', 'agent/backtest/metrics.py', 'agent/backtest/loaders/base.py', 'agent/src/tools/backtest_tool.py']
    for p in source_files:
        archive = out / 'owner_sources' / p
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes((ROOT / p).read_bytes())
    save(out / 'source_manifest.json', {p: sha(ROOT / p) for p in source_files})
    def call(tool, **kw):
        result = json.loads(tool.execute(**kw))
        receipts.append({'tool': tool.name, 'arguments': kw, 'result': result})
        save(out / 'tool_receipts.json', receipts)
        assert result.get('status') == 'ok', result
        return result
    previous = read(PRIOR / 'orb_results.json')
    for period in periods:
        for cost, scale in [('standard', 1), ('stress', 2)]:
            key = 'US_ORB_' + period + '_' + cost
            old = next(r for r in previous['accounts'] if r['cost'] == cost)
            oldrun = Path(old['run_dir'])
            cfg = read(oldrun / 'config.json')
            bridge = yaml.safe_load((oldrun / 'data_bridge.yaml').read_text())
            if period != 'control':
                cfg.update(start_date=plan['warmup_start'], evaluation_start_date=plan['period'][0], end_date=plan['period'][1])
                cfg['us_corporate_actions'] = read(HERE / 'corporate_actions.json')['events']
                if monthly:
                    selected = next(r for r in admission['months'] if r['period'] == period)
                    cfg.update({k: selected[k] for k in ['start_date', 'evaluation_start_date', 'end_date']})
                    cfg['us_corporate_actions'] = [r for r in cfg['us_corporate_actions'] if cfg['start_date'] <= r['date'] <= cfg['end_date']]
                cal = xcals.get_calendar('XNYS', start='2025-09-01', end='2026-11-01')
                cfg['us_settlement_dates'] = [str(d.date()) for d in cal.sessions]
                # Bound each native input to its own warmup/account window;
                # the original full-year source is retained unchanged.
                import pandas as pd
                entries = []
                for r in acquired['receipts']:
                    frame = pd.read_csv(r['path'], index_col=0, parse_dates=True).loc[cfg['start_date']:cfg['end_date']]
                    target = out / 'inputs' / period / (r['symbol'] + '.csv')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    frame.to_csv(target, index_label='date')
                    entries.append({'symbol': r['symbol'], 'type': 'csv', 'path': str(target)})
                bridge = {'sources': entries}
                assert cfg['codes'] == plan['symbols']
                for r in acquired['receipts']:
                    assert sha(r['path']) == r['sha256']
            h = call(CreateHypothesisTool(), title=key, status='testing', universe='equity_us', thesis='Unchanged frozen minute adaptation, same conditional nine-name universe; supplementary history and old-period engine controls. Monthly mode uses separate initial capital per admitted month, no concatenation.', signal_definition='Exact prior ORB adaptation bytes, minute close to next open, unchanged costs and native funded state', data_sources=['local'], skills=['minute-analysis', 'strategy-dev-manager'], invalidation_notes='Later-selected fixed universe; not independent OOS or original second/limit reproduction')['hypothesis']
            hid = h['hypothesis_id']
            g = call(GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=cfg['start_date'], end_date=cfg['end_date'])
            run = Path(g['run_dir'])
            call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
            signal = run / 'code/signal_engine.py'
            code = (PRIOR / 'orb_signal.py').read_text()
            ast.parse(code)
            signal.write_text(code)
            artifact = call(SdmRegisterTool(), artifact_type='strategy', name=key, hypothesis_id=hid, universe='equity_us', source_url='https://github.com/alpacahq/Momentum-Trading-Example', signal_definition='Exact prior minute adaptation', entry_rules='Completed minute conditions, next observed open', exit_rules='Frozen stop/MACD/3R/15:45 rules', position_sizing='Initial cash 0.1% stop distance risk, native whole shares and settlement', signal_engine_path=str(signal), developer='Local research', model_version=HERE.name, artifact_version=sha(signal), intended_use='Supplemental conditional historical evidence', limitations='Later-selected nine stocks; no historical seconds, limit queue, independent OOS or deployment')['artifact']
            cfg.update(artifact_id=artifact['id'], bench_type='initial')
            save(run / 'config.json', cfg)
            (run / 'data_bridge.yaml').write_text(yaml.safe_dump(bridge))
            os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG'] = str(run / 'data_bridge.yaml')
            result = json.loads(run_backtest(str(run)))
            save(run / 'backtest_tool_receipt.json', result)
            if result.get('status') == 'ok':
                call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes='Frozen supplementary historical account; no production or OOS qualification')
            call(SdmStatusTool(), action='disable', artifact_id=artifact['id'], reason='Conditional historical research only; fixed future-selected universe and original execution source gaps')
            benches = [asdict(b) for b in get_store().get_bench_history(artifact['id'])]
            save(run / 'bench_readback.json', benches)
            accounts.append({'key': key, 'period': period, 'cost': cost, 'run_dir': str(run), 'status': result.get('status'), 'bench': result.get('bench_record'), 'artifact_id': artifact['id'], 'bench_rows': len(benches), 'old_run_dir': str(oldrun)})
            save(HERE / 'results.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'accounts': accounts, 'independent_oos': False, 'production_eligible': False, 'orders_submitted': 0})
            print('NATIVE', key, result.get('status'), result.get('bench_record'), flush=True)

if __name__ == '__main__':
    main(monthly='--monthly' in sys.argv)
