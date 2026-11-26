"""Independent source/count/label and real native diagnostic reconciliation."""
from datetime import datetime, timezone
import math
import re

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from backtest.loaders.sec_earnings_text import extract_narrative
from backtest.loaders.source_archive import read_capture_bytes
from freeze import HERE, PARENT, read, save, sha
from prepare import panel


def ascii_tokens(text):
    """Independent character scanner, not the primary regex/list expression."""
    word = []
    for char in text + ' ':
        if 'A' <= char <= 'Z' or 'a' <= char <= 'z':
            word.append(char.upper())
        elif word:
            yield ''.join(word); word = []


def main():
    assert not (HERE / 'independent_verification.json').exists()
    frozen = read(HERE / 'implementation_freeze.json')['files']
    for name, digest in frozen.items():
        assert sha(name) == digest, name
    protocol = read(HERE / 'protocol.json'); out = HERE / 'runtime'
    for key, row in protocol['inputs'].items():
        assert sha(row['path']) == row['sha256'], key
    result = read(HERE / 'screen_results.json')
    source = (HERE / 'references/LM2014.cat').read_text().splitlines()
    uncertain = set(); inside = False
    for row in source:
        if not row.strip():
            continue
        if row[0] not in ' \t':
            inside = row == 'UNCERTAINTY'
        elif inside:
            uncertain.add(row.strip().split()[0])
    assert len(uncertain) == 297
    counts = {}; ready = []
    for path in sorted((PARENT / 'runtime/corpus').glob('*/result.json')):
        row = read(path)
        if row['status'] != 'text_ready':
            continue
        doc = read(path.parent / 'narrative.json')
        words = [word for sentence in doc['sentences'] for word in ascii_tokens(sentence)]
        counts[path.parent.name] = (len(words), sum(word in uncertain for word in words))
        ready.append(path.parent)
    assert len(counts) == 5678
    # Genuine source-byte decompression and current native cleaner replay for
    # first/middle/last fixed source keys, not just digest checks on JSON.
    reparsed = []
    for folder in [ready[0], ready[len(ready) // 2], ready[-1]]:
        row = read(folder / 'result.json'); receipt = read(folder / 'exhibit.receipt.json')
        body = read_capture_bytes(receipt)
        text = extract_narrative(body, plain_text=row['admitted_header']['exhibit_url'].lower().endswith('.txt'))
        assert text == read(folder / 'narrative.json'), str(folder)
        reparsed.append(dict(key=folder.name, source_bytes=len(body), narrative_sha256=row['narrative_sha256']))
    fraction = panel(out / 'fraction.csv'); raw = panel(out / 'raw.csv')
    baseline = panel(protocol['inputs']['baseline']['path'])
    mapping = {(symbol, event['decision']): event for symbol, events in read(protocol['inputs']['event_manifest']['path']).items() for event in events}
    cells = 0; admitted = 0; unknown = 0; excerpt_tokens = 0; excerpt_uncertain = 0
    for row in read(out / 'snapshots.json'):
        day = pd.Timestamp(row['decision']); symbol = row['symbol']; cells += 1
        event = mapping.get((symbol, row['decision']))
        if row['fraction'] is None:
            assert pd.isna(fraction.at[day, symbol]); unknown += 1
            continue
        assert event is not None
        key = event['issuer_cik'].zfill(10) + '__' + event['accession']
        n, u = counts[key]; assert (n, u) == (row['tokens'], row['uncertain_tokens'])
        assert fraction.at[day, symbol] == u / n == row['fraction']
        assert (pd.isna(raw.at[day, symbol]) if pd.isna(baseline.at[day, symbol]) else raw.at[day, symbol] == -u / n)
        admitted += 1; excerpt_tokens += n; excerpt_uncertain += u
    assert cells == 20790
    matched = panel(out / 'matched_baseline.csv')
    pd.testing.assert_frame_equal(matched, baseline.where(raw.notna()), check_exact=True)
    # Verify every finite target against nominal raw-price month endpoints.
    prices = panel(HERE.parent / 'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv')
    labels = panel(protocol['inputs']['labels']['path'])
    cal = xcals.get_calendar('XNYS', start='2022-01-01', end='2027-12-31')
    label_cells = 0
    for day in labels.index:
        next_month = day.to_period('M') + 1
        end = cal.sessions_in_range(next_month.start_time, next_month.end_time.normalize())[-1].tz_localize(None)
        for symbol, value in labels.loc[day].dropna().items():
            expected = prices.at[end, symbol] / prices.at[day, symbol] - 1
            assert abs(value - expected) < 2e-15, (day, symbol, value, expected)
            label_cells += 1
    diagnostics = []; ic_cells = group_cells = 0; max_ic_error = max_group_error = 0.
    for entry in read(out / 'factor_receipts.json'):
        folder = out / 'diagnostics' / entry['policy'] / entry['split']
        # Match the actual default CSV parser used by the owning native tool.
        f = pd.read_csv(folder / 'factor.csv', index_col=0, parse_dates=True)
        y = pd.read_csv(folder / 'returns.csv', index_col=0, parse_dates=True)
        actual_ic = panel(folder / 'analysis/ic_series.csv').iloc[:, 0]
        actual_nav = panel(folder / 'analysis/group_equity.csv')
        nav = np.ones(5); expected_ic = []
        for day in f.index:
            shared = [s for s in f.columns if pd.notna(f.at[day, s]) and pd.notna(y.at[day, s])]
            fv = [f.at[day, s] for s in shared]; rv = [y.at[day, s] for s in shared]
            ic = float(spearmanr(fv, rv).statistic)
            expected_ic.append(ic); error = abs(ic - actual_ic.at[day]); assert error < 5e-14
            max_ic_error = max(max_ic_error, error); ic_cells += 1
            # Stable column-order tie resolution independently matches native
            # rank(method=first), linear qcut boundaries on ranks1..N.
            ordered = sorted(range(len(shared)), key=lambda j: (fv[j], j))
            n = len(ordered)
            for g in range(5):
                values = [rv[ordered[i]] for i in range(n)
                          if (i + 1 >= 1 + g * (n - 1) / 5 if g == 0 else i + 1 > 1 + g * (n - 1) / 5)
                          and i + 1 <= 1 + (g + 1) * (n - 1) / 5]
                nav[g] *= 1 + math.fsum(values) / len(values)
                error = abs(nav[g] - actual_nav.at[day, f'Group_{g+1}']); assert error < 2e-13
                max_group_error = max(max_group_error, error); group_cells += 1
        expected_ic = np.array(expected_ic); std = float(np.std(expected_ic, ddof=1))
        summary = dict(ic_mean=round(float(expected_ic.mean()), 6), ic_std=round(std, 6),
                       ir=round(float(expected_ic.mean()) / std, 4),
                       ic_positive_ratio=round(float((expected_ic > 0).mean()), 4), ic_count=len(expected_ic))
        assert summary == read(folder / 'analysis/ic_summary.json')
        diagnostics.append(dict(policy=entry['policy'], split=entry['split'], independent_summary=summary))
    for name, digest in frozen.items():
        assert sha(name) == digest, name
    save(HERE / 'independent_verification.json', dict(verified_at=datetime.now(timezone.utc).isoformat(),
         actual_native_diagnostic_calls=result['actual_factor_analysis_calls'],
         source_excerpts_independently_counted=len(counts), real_raw_exhibit_cleaning_replays=reparsed,
         decision_cells=cells, admitted_cells=admitted, unknown_cells=unknown,
         decision_excerpt_tokens=excerpt_tokens, decision_uncertainty_tokens=excerpt_uncertain,
         verified_nominal_price_labels=label_cells, IC_cells_checked=ic_cells, group_NAV_cells_checked=group_cells,
         max_IC_error=max_ic_error, max_group_NAV_error=max_group_error, diagnostics=diagnostics,
         same_mask_baseline_exact=True, CSV_parser='actual native default pandas parser',
         new_accounts=0, new_benches=0, independent_OOS=False, historical_first_seen_certified=False,
         goal_complete=False, orders=0, services_changed=False))
    print('VERIFIED', len(counts), 'excerpts', cells, 'cells', ic_cells, 'IC', group_cells, 'groupNAV', flush=True)


if __name__ == '__main__':
    main()
