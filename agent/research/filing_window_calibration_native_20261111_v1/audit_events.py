"""Independent SEC acceptance/latest-complete endpoint audit, without native selector."""
from pathlib import Path
from collections import defaultdict
import ast
import pandas as pd
import exchange_calendars as xcals
from common import HERE, ROOT, read, save, sha

def main():
    prep = read(HERE / 'runtime/inputs_v1/prepared.json')
    archive = read(HERE.parent / 'quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json')['sources']
    by_cik = defaultdict(dict)
    source_paths = []
    for path, digest in prep['source_and_input_hashes'].items():
        if path not in archive and not path.endswith('/submissions.json'):
            continue
        if not path.endswith('.json') or 'submissions' not in Path(path).name:
            continue
        assert sha(path) == digest
        root = read(path)
        block = root.get('filings', {}).get('recent', root)
        if not all(k in block for k in ['form', 'items', 'accessionNumber', 'acceptanceDateTime', 'reportDate']):
            continue
        cik = Path(path).parent.name
        source_paths.append(path)
        fields = [block[k] for k in ['form', 'items', 'accessionNumber', 'acceptanceDateTime', 'reportDate']]
        for form, items, accession, accepted, reported in zip(*fields, strict=True):
            if form != '8-K' or '2.02' not in (items or '').split(',') or not accepted or not reported:
                continue
            stamp = pd.Timestamp(accepted)
            if pd.isna(stamp) or stamp.tzinfo is None:
                continue
            known = stamp.tz_convert('UTC') + pd.Timedelta(hours=1)
            assert accession not in by_cik[cik] or by_cik[cik][accession] == known
            by_cik[cik][accession] = known
    members = read(HERE.parent / 'high52_momentum_native_20261106_v1/protocol.json')['issuer_members']
    identities = {names[0] + '.US': cik for cik, names in members.items() if len(names) == 1}
    cal = xcals.get_calendar('XNYS', start='2020-01-01', end='2026-10-01')
    schedule = cal.schedule.loc['2022-10-01':'2026-09-30']
    clocks = pd.DatetimeIndex(schedule.close)
    successor = {r['symbol'] + '.US': r for r in read(HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json')['events'] if r['kind'] == 'HOLDING_COMPANY_SUCCESSION'}
    reference = pd.read_csv(HERE.parent / 'high52_momentum_native_20261106_v1/inputs/US/factors/MOM.csv', index_col=0, parse_dates=True)
    manifest = read(HERE / 'runtime/inputs_v1/post_event_manifest.json')
    observed = {(s, e['decision']): e for s, values in manifest.items() for e in values}
    expected_keys = set()
    for symbol in reference:
        lineage = successor.get(symbol)
        events = []
        for cik in [identities[symbol]] + ([lineage['new_issuer_cik']] if lineage else []):
            for accession, known in by_cik[cik].items():
                if lineage:
                    effective = cal.session_open(lineage['effective_date'])
                    if (cik == identities[symbol] and known >= effective) or (cik != identities[symbol] and known < effective):
                        continue
                first = int(clocks.searchsorted(known, side='left'))
                end = first + 3
                if end < len(clocks):
                    events.append((known, accession, cik, first, end))
        for decision in reference.index:
            if pd.isna(reference.at[decision, symbol]):
                continue
            cutoff = schedule.at[decision, 'close']
            candidates = [e for e in events if cutoff - pd.Timedelta(days=90) <= e[0] and clocks[e[4]] <= cutoff]
            if not candidates:
                assert (symbol, str(decision.date())) not in observed
                continue
            known, accession, cik, first, end = max(candidates, key=lambda e: (e[0], e[1]))
            key = symbol, str(decision.date())
            expected_keys.add(key)
            row = observed[key]
            assert row['accession'] == accession and row['issuer_cik'] == cik and pd.Timestamp(row['known_at']) == known
            assert row['sessions'] == [str(x.date()) for x in schedule.index[first:end+1]]
            assert pd.Timestamp(row['window_close_utc']) == clocks[end]
            assert known <= clocks[first] <= clocks[end] <= cutoff
    assert expected_keys == set(observed)
    current = ROOT / 'agent/backtest/loaders/filing_windows.py'
    previous = HERE / 'runtime/owner_sources/filing_windows.py'
    def without_docstring(path):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                node.body.pop(0)
        return ast.dump(tree, include_attributes=False)
    assert without_docstring(current) == without_docstring(previous)
    save(HERE / 'event_input_validation.json', {'selected_cells_independently_rebuilt': len(expected_keys), 'source_files': len(source_paths), 'raw_item202_records_by_CIK': sum(len(r) for r in by_cik.values()), 'clocks_sessions_latest_complete_and_lineage_equal': True, 'native_owner_change_documentation_only': True, 'source_vintage_certified': False, 'calendar_extension_to_2021_account_permitted': False, 'reason': 'Early price history exists but native company-action contracts only cover 2023 onward'})
    print('EVENT_AUDIT', len(expected_keys), 'selected cells', len(source_paths), 'authenticated files', flush=True)

if __name__ == '__main__':
    main()
