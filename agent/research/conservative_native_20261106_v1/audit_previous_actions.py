"""Identify actual old journals affected by price-factor share fabrication."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess
import sys

from common import HERE, ROOT, RESEARCH as R, read, save, sha


def disable_batch(batch, items):
    os.environ.update(VIBE_TRADING_HOME=str(batch),
                      VIBE_TRADING_HYPOTHESES_PATH=str(batch / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    store = get_store()
    receipts = []
    reason = ('INVALID_ACCOUNT_EVIDENCE: actual journal multiplied parent holdings by '
              'a vendor price-adjustment factor representing a distribution. Some '
              'runs also booked the child entitlement. Preserve benchmarks for audit; '
              'these returns are not eligible for historical ranking until native rerun. '
              'See conservative_native_20261106_v1/previous_action_impact.json.')
    for row in items:
        aid = row['artifact_id']
        before = len(store.get_bench_history(aid))
        result = json.loads(SdmStatusTool().execute(action='disable', artifact_id=aid, reason=reason))
        assert result['status'] == 'ok', result
        receipts.append(result)
        artifact = store.get_artifact(aid)
        if artifact.hypothesis_id:
            result = json.loads(UpdateHypothesisTool().execute(hypothesis_id=artifact.hypothesis_id,
                                                             status='exploring', invalidation_notes=reason))
            assert result['status'] == 'ok', result
            receipts.append(result)
        assert len(store.get_bench_history(aid)) == before
        receipts.append(json.loads(SdmStatusTool().execute(action='detail', artifact_id=aid)))
    save(batch / 'price_adjustment_invalidation_receipts.json', receipts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch')
    args = parser.parse_args()
    if args.batch:
        rows = read(HERE / 'previous_action_impact.json')['affected_runs']
        disable_batch(Path(args.batch), [r for r in rows if r['batch'] == args.batch])
        return
    amendment = read(HERE / 'execution_contract.json')
    suspect = {(a['original']['symbol'], a['original']['date']) for a in amendment['audit']
               if a['resolution'] in {'PRICE_ONLY_DISTRIBUTION_FACTOR_REMOVED', 'UNKNOWN_ENTITLEMENT_FAIL_CLOSED'}}
    rows, scanned = [], defaultdict(int)
    for name in ['native_factor_migration_20261106_v1', 'paper_factor_rd_20261106_v1', 'sue_native_20261106_v1']:
        for path in (R / name / 'runtime').rglob('corporate_action_journal.json'):
            scanned[name] += 1
            bad = [a for a in read(path) if a['kind'] == 'split' and a.get('held_size', 0) > 0 and (a['symbol'], a['date']) in suspect]
            if not bad:
                continue
            run = path.parent.parent
            config = read(run / 'config.json')
            batch = next(parent for parent in run.parents if (parent / 'strategy_store.db').exists())
            rows.append({'project': name, 'run_dir': str(run), 'batch': str(batch),
                         'artifact_id': config['artifact_id'], 'journal_sha256': sha(path),
                         'bad_actions': bad, 'complete_metrics_present': (path.parent / 'metrics.csv').exists()})
    report = {'scanned_journals': dict(scanned), 'affected_runs': rows,
              'affected_count': len(rows), 'old_values_preserved': True,
              'scope': 'Actual held-share journals in three native research cohorts; not exhaustive all-project audit',
              'SUE_identified_bug_exposure': sum(r['project']=='sue_native_20261106_v1' for r in rows),
              'orders_submitted': 0}
    save(HERE / 'previous_action_impact.json', report)
    for batch in sorted({r['batch'] for r in rows}):
        subprocess.run([sys.executable, str(Path(__file__).resolve()), '--batch', batch], check=True)
    for name in {r['project'] for r in rows}:
        path = R / name / 'README.md'
        if path.exists():
            old = path.read_text()
            marker = '> 2026-11-06 公司行动更正：'
            if marker not in old:
                path.write_text(marker + '部分原生账户将供应商价格调整系数错误计为拆股，受影响记录已禁用，不能再用于历史排名。原始数值保留供审计；范围见 [影响清单](../conservative_native_20261106_v1/previous_action_impact.json)。ETF 对照及未触及这些事件的账户须分别判断。\n\n' + old)
    print({'scanned': dict(scanned), 'affected': len(rows), 'batches': len({r['batch'] for r in rows})})


if __name__ == '__main__':
    main()
