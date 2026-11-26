"""Read-only reconciliation of the six native variance-gap account cases.

The immutable CORN financial auditor is reused for actual fills, actions,
receivables, settled cash, close marks and NAV. No strategy, gap-state rule,
loader, desired allocation or hypothetical return engine is imported here.
Run only after the parent confirms that the cohort and its writers terminated.
"""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sqlite3
import traceback

from common import HERE, read, sha


REPORT = HERE / 'independent_cash_audit.json'
LEGACY = HERE.parent / 'corn_pattern_allocation_native_20261117_v1/independent_cash_audit.py'
LEGACY_SHA = '6ad892d373e6c56ad3dfb3ac03095a7c3d44345dea720d48478821f7a8fd32d5'
PROTOCOL_SHA = '5975844caed38ef0c93f6118f166651b9b3d7dd5fabfe87b8e7899fdf07be103'


def now():
    return datetime.now(timezone.utc).isoformat()


def write_report(value):
    REPORT.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def financial_auditor():
    assert sha(LEGACY) == LEGACY_SHA
    spec = importlib.util.spec_from_file_location('_immutable_monthly_cash_reconciliation', LEGACY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The imported module is audit code only. Its common module resolves to
    # this study; its main/report-writing function is never called.
    assert module.HERE == HERE
    return module


def frozen_owner_map():
    frozen = read(HERE / 'implementation_freeze.json')
    mappings = [frozen[k] for k in ['owners', 'files'] if isinstance(frozen.get(k), dict)]
    assert mappings, 'An explicit frozen native owner map is required'
    owners = {}
    for mapping in mappings:
        for name, digest in mapping.items():
            assert isinstance(digest, str) and len(digest) == 64
            if name in owners:
                assert owners[name] == digest
            owners[name] = digest
    assert owners
    return owners


def assert_unchanged(owners, protocol):
    assert sha(HERE / 'protocol.json') == PROTOCOL_SHA
    assert sha(LEGACY) == LEGACY_SHA
    for name, digest in owners.items():
        assert sha(name) == digest, name
    for name, digest in protocol['original14financial_files_exact'].items():
        assert sha(name) == digest, name


def audit_case(row, protocol, db, legacy):
    artifact_id = row.get('artifact_id')
    actual_benches = [dict(b) for b in db.execute(
        'SELECT * FROM bench_history WHERE artifact_id=?', (artifact_id,)).fetchall()]
    run = Path(row['run_dir']) if row.get('run_dir') else None
    if not row.get('complete'):
        assert row.get('calendar_cagr') is None and row.get('max_drawdown') is None
        assert not actual_benches, 'Failed native case cannot be counted as a completed bench'
        assert row.get('error') or row.get('native_error') or row.get('native_status') != 'ok'
        # Preserve pre-engine/tool failures as UNKNOWN too. Do not invent
        # missing financial artifacts or an account exit status for them.
        if run is None or not (run / 'state.json').exists() or not (run / 'backtest_tool_receipt.json').exists():
            return dict(case=row['key'], complete=False, return_evidence='UNKNOWN',
                        run_dir=str(run) if run else None, actual_initial_benches=0,
                        calendar_cagr=None, max_drawdown=None,
                        error=row.get('error') or row.get('native_error'),
                        native_status=row.get('native_status'),
                        missing_state_or_tool_receipt=True,
                        actual_fills_or_NAV_audited=False)
        result = legacy.audit_account(row, protocol, db)
        assert not result['complete'] and result['actual_initial_benches'] == 0
        result.update(calendar_cagr=None, max_drawdown=None, actual_fills_or_NAV_audited=False)
        return result
    assert run is not None and len(actual_benches) == 1
    cfg = read(run / 'config.json')
    codes = cfg['codes']
    assert len(codes) == len(set(codes)) == protocol['account']['execution_symbols'] == 503
    quote_files = sorted((run / 'artifacts').glob('ohlcv_*.csv'))
    assert len(quote_files) == 503
    assert {q.name[len('ohlcv_'):-len('.csv')] for q in quote_files} == set(codes)
    assert set(cfg['rebalance_mask']) == set(protocol['budget_by_execution'])
    assert len(cfg['rebalance_mask']) == 42
    result = legacy.audit_account(row, protocol, db)
    assert result['complete'] and result['actual_initial_benches'] == 1
    assert result['equity_rows'] == result['cash_journal_rows'] == 877
    result.update(actual_quote_artifacts_checked=503,
                  actual_quote_sha256={q.name: sha(q) for q in quote_files},
                  actual_fills_or_NAV_audited=True)
    # The reused function examines every scheduled NAV date. Also reject
    # orphan fills/actions outside that real output calendar.
    nav_dates = set(legacy.pd.read_csv(run / 'artifacts/equity.csv', index_col=0).index)
    fill_dates = {json.loads(line)['timestamp'][:10]
                  for line in (run / 'artifacts/fills.jsonl').read_text().splitlines()}
    action_dates = {r['processed_session'] for r in read(run / 'artifacts/corporate_action_journal.json')}
    assert fill_dates <= nav_dates and action_dates <= nav_dates
    return result


def main():
    previous = read(REPORT) if REPORT.exists() else {}
    attempts = list(previous.get('attempts', []))
    audited = []
    attempt = dict(started_at=now(), script_sha256=sha(Path(__file__)))
    try:
        protocol = read(HERE / 'protocol.json')
        native = read(HERE / 'native_results.json')
        assert native['status'] == 'six_attempts_terminal'
        assert native['attempts'] == 6
        rows = native['accounts']
        assert len(rows) == 6
        assert {r['key'] for r in rows} == {
            policy + '_' + cost for policy in protocol['policies'] for cost in protocol['costs']}
        owners = frozen_owner_map()
        assert_unchanged(owners, protocol)
        legacy = financial_auditor()
        dbpath = HERE / 'runtime/accounts/strategy_store.db'
        assert dbpath.exists()
        with sqlite3.connect(dbpath.as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            actual_artifacts = [dict(r) for r in db.execute('SELECT * FROM artifacts')]
            actual_benches = [dict(r) for r in db.execute('SELECT * FROM bench_history')]
            ids = [r['artifact_id'] for r in rows if r.get('artifact_id')]
            assert len(ids) == len(set(ids))
            assert {r['id'] for r in actual_artifacts} == set(ids)
            assert all(r['status'] == 'disabled' for r in actual_artifacts)
            for row in rows:
                audited.append(audit_case(row, protocol, db, legacy))
            assert len(actual_benches) == sum(a['actual_initial_benches'] for a in audited)
            assert all(b['bench_type'] == 'initial' for b in actual_benches)
        assert_unchanged(owners, protocol)
        complete = sum(a['complete'] for a in audited)
        attempt.update(status='passed', finished_at=now())
        attempts.append(attempt)
        report = dict(status='passed' if complete == 6 else 'audited_with_UNKNOWN_accounts',
                      actual_cases_audited=len(audited), complete_accounts=complete,
                      UNKNOWN_cases=len(audited)-complete,
                      actual_initial_benches=sum(a['actual_initial_benches'] for a in audited),
                      actual_disabled_artifacts=len(actual_artifacts),
                      total_native_NAV_rows_checked=sum(a.get('equity_rows', 0) for a in audited),
                      total_actual_fills_checked=sum(a.get('actual_fill_count', 0) for a in audited),
                      audits=audited, attempts=attempts,
                      generic_auditor=dict(path=str(LEGACY), sha256=LEGACY_SHA,
                                           imported_role='Immutable actual-transaction reconciliation only'),
                      protocol_sha256=PROTOCOL_SHA, original_financial_files_exact=14,
                      no_strategy_or_gap_state_or_desired_target_import=True,
                      no_strategy_or_owner_or_config_or_input_mutation=True,
                      no_independent_hypothetical_NAV_or_return_engine=True,
                      method='Native actual fills/actions/claims/settledcash/marks/NAV and SQLite readback only;state/target audit belongs to its separate owner')
        write_report(report)
        print('VARIANCE_GAP_INDEPENDENT_CASH_AUDIT', report['status'], complete,
              report['actual_initial_benches'], report['total_native_NAV_rows_checked'],
              report['total_actual_fills_checked'], flush=True)
    except Exception:
        attempt.update(status='failed', finished_at=now(), traceback=traceback.format_exc())
        attempts.append(attempt)
        write_report(dict(status='failed', attempts=attempts, partial_completed_audits=audited,
                          no_strategy_or_owner_or_config_or_input_mutation=True))
        raise


if __name__ == '__main__':
    main()
