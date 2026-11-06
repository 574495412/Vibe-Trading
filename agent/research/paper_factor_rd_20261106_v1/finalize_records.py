"""Retain native benches and write research rejection/status via native APIs."""
import argparse
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'agent'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True)
    parser.add_argument('--superseded', action='store_true')
    args = parser.parse_args()
    out = HERE / 'runtime' / args.batch
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store

    receipts = []
    store = get_store()
    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        assert result['status'] == 'ok', result
        receipts.append({'tool': tool.name, 'arguments': kwargs, 'result': result})
        return result

    factors = json.loads(((out / 'factor_results.json') if args.superseded else (HERE / 'factor_results.json')).read_text())
    if args.superseded:
        artifacts = store.list_artifacts()
        for artifact in artifacts:
            reason = 'SUPERSEDED_INVALID_BATCH: stale eligibility across ended quote series contaminated stock selection. Retain all runs/benches for audit; main_v2 corrects missing current quote eligibility without changing frozen hypotheses. Factor calculations unaffected but use final batch records.'
            before = len(store.get_bench_history(artifact.id))
            call(SdmStatusTool(), action='disable', artifact_id=artifact.id, reason=reason)
            if artifact.hypothesis_id:
                call(UpdateHypothesisTool(), hypothesis_id=artifact.hypothesis_id, status='exploring', invalidation_notes=reason)
            assert len(store.get_bench_history(artifact.id)) == before
    else:
        rows = json.loads((HERE / f'verification_{args.batch}.json').read_text())['accounts']
        for name, factor in factors.items():
            stats = factor['result']
            passed = stats['ic_mean'] > .03 and stats['ir'] > .5 and stats['ic_positive_ratio'] > .55
            if not passed:
                reason = f"Frozen factor gate failed: IC={stats['ic_mean']}, IR={stats['ir']}, positive={stats['ic_positive_ratio']}. Signed hypothesis retained; no reversal. PRET is a matched control, not a newly discovered alpha."
                call(SdmStatusTool(), action='disable', artifact_id=factor['artifact_id'], reason=reason)
        for row in rows:
            if row['name'] in ('MAX_LOW', 'FIP_CONT'):
                status = 'rejected'
                reason = 'REJECT: signed factor fails frozen IC/IR/stability gates. Full account outcomes, including unsupported-action UNKNOWN, are separately retained; no independent OOS or promotion approval.'
                call(SdmStatusTool(), action='disable', artifact_id=row['artifact_id'], reason=reason)
            elif not row['complete']:
                status = 'exploring'
                reason = 'UNKNOWN: ' + row['failure_reason'] + '. No complete return or successful bench may be imputed.'
            else:
                status = 'exploring'
                reason = 'Completed historical control with reconciled native NAV/cash/targets. Not a new alpha or independent OOS; no promotion.'
            call(UpdateHypothesisTool(), hypothesis_id=row['hypothesis_id'], status=status, invalidation_notes=reason)
            call(SdmStatusTool(), action='detail', artifact_id=row['artifact_id'])
            assert store.get_artifact(row['artifact_id']).approver is None
            assert len(store.get_bench_history(row['artifact_id'])) == row['bench_rows']
        (out / 'factor_results.json').write_text(json.dumps(factors, indent=2) + '\n')
    (out / 'final_lifecycle_receipts.json').write_text(json.dumps(receipts, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'batch': args.batch, 'native_lifecycle_calls': len(receipts), 'bench_history_preserved': True}))


if __name__ == '__main__':
    main()
