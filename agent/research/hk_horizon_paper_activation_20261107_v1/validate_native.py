"""Validate the deployed SignalEngine through the native research lifecycle."""
from dataclasses import asdict
from pathlib import Path
import hashlib
import json
import os

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent/'hk_bonus_horizon_rd_20261107_v4'
OUT = HERE/'native_validation'


def save(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False)+'\n')


def main():
    OUT.mkdir(exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(OUT), VIBE_TRADING_HYPOTHESES_PATH=str(OUT/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(OUT/'strategy_store.db'), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(OUT),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT/'agent/research'), VIBE_TRADING_DATA_CACHE='false',
        MPLCONFIGDIR=str(OUT/'matplotlib'), OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    from src.trading.hk_horizon_signal import STRATEGY
    receipts = []
    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({'tool': tool.name, 'result': result})
        save(OUT/'receipts.json', receipts)
        assert result['status'] == 'ok', result
        return result
    title = 'HK 63-session tilt native paper adapter parity'
    hid = call(CreateHypothesisTool(), title=title, thesis='No new return claim; validate native adapter against frozen v4 before paper observation.',
        status='testing', universe='equity_hk', signal_definition=STRATEGY)['hypothesis']['hypothesis_id']
    source = next(r for r in json.loads((PRIOR/'results.json').read_text())['accounts']
                  if r['key'] == 'primary_full_63_0_tilt_standard_gross_last_gross')
    cfg = json.loads((Path(source['run_dir'])/'config.json').read_text())
    run = Path(call(GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=cfg['start_date'], end_date=cfg['end_date'])['run_dir'])
    call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
    module = ROOT/'agent/src/trading/hk_horizon_signal.py'
    (run/'code/signal_engine.py').write_bytes(module.read_bytes())
    art = call(SdmRegisterTool(), artifact_type='strategy', name=title, universe='equity_hk', hypothesis_id=hid,
        signal_definition=STRATEGY, entry_rules='Previous close, every 63 exchange sessions, Top5',
        exit_rules='Native rebalance deltas', position_sizing='80 percent, HKD100000, retained uninvestable cash',
        signal_engine_path=str(run/'code/signal_engine.py'), developer='Local native broker-paper extension',
        model_version='hk_horizon_paper_v1', artifact_version=hashlib.sha256(module.read_bytes()).hexdigest(),
        intended_use='User-authorized experimental paper observation; no independent validation',
        limitations='Historical selection; fixed cohort; no stable excess or live authorization')['artifact']
    cfg.update(artifact_id=art['id'], bench_type='initial')
    save(run/'config.json', cfg)
    (run/'data_bridge.yaml').write_bytes((Path(source['run_dir'])/'data_bridge.yaml').read_bytes())
    os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG'] = str(run/'data_bridge.yaml')
    result = json.loads(run_backtest(str(run)))
    save(OUT/'backtest_receipt.json', result)
    assert result['status'] == 'ok' and result['bench_record']['status'] == 'recorded', result
    call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes='Native adapter parity; not independent OOS')
    benches = [asdict(b) for b in get_store().get_bench_history(art['id'])]
    assert len(benches) == 1
    save(OUT/'bench_readback.json', benches)
    # Exact paths, fills and weights must match, not merely rounded summary metrics.
    comparison = {}
    for name in ['equity.csv', 'trades.csv', 'target_positions.csv', 'positions.csv']:
        old = Path(source['run_dir'])/'artifacts'/name
        new = run/'artifacts'/name
        if old.exists() and new.exists():
            import pandas as pd
            a, b = pd.read_csv(old), pd.read_csv(new)
            pd.testing.assert_frame_equal(a, b)
            comparison[name] = {'rows': len(a), 'exact': True}
    assert comparison, 'No account artifacts compared'
    save(HERE/'native_validation.json', {'run_dir': str(run), 'hypothesis_id': hid, 'artifact_id': art['id'],
        'bench_rows': len(benches), 'bench_record': result['bench_record'], 'comparison': comparison,
        'strategy_module_sha256': hashlib.sha256(module.read_bytes()).hexdigest(), 'independent_oos': False})
    print(json.dumps({'run_dir': str(run), 'bench_recorded': True, 'comparison': comparison}))


if __name__ == '__main__': main()
