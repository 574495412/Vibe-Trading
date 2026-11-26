"""Same-annual native income admission then Registry and actual factor_analysis."""
from collections import Counter
from pathlib import Path
import hashlib, json
import numpy as np
import pandas as pd
from common import HERE, read, save, sha, panel
from backtest.loaders.sec_annual_net_income import index_annual_net_income_facts, annual_net_income_snapshot
from src.factors.registry import Registry
from screen_stage import finish


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def main():
    assert not (HERE / 'runtime').exists()
    p = read(HERE / 'research_protocol.json')
    frozen = read(HERE / 'implementation_freeze.json')
    for path, expected in {**frozen['owner_hashes'], **frozen['input_hashes']}.items():
        assert sha(path) == expected, path
    baseline, labels, nominal = [panel(p['inputs'][key]) for key in ['baseline', 'labels', 'nominal']]
    dates, codes = baseline.index, baseline.columns
    nominal = nominal.reindex(index=dates, columns=codes)
    assert baseline.shape == (42, 495) and labels.index.equals(dates) and labels.columns.equals(codes)
    income = baseline * np.nan
    equity = panel(p['inputs']['prior_common_panel'])
    out = HERE / 'runtime/analysis'
    (out / 'issuers').mkdir(parents=True)
    states_count = prefixes = future_rows = future_issuers = 0
    reasons = Counter()
    for number, path in enumerate(sorted(Path(p['inputs']['prior_issuer_root']).glob('*.json')), 1):
        old = read(path)
        source = read(Path(p['inputs']['financial_source_root']) / path.name)
        facts_path = next(s for s in source['sources'] if s.endswith('/companyfacts.json'))
        index = index_annual_net_income_facts(read(facts_path))
        proofs, states = {}, []
        relevant = [state for state in old['states'] if pd.Timestamp(state['decision']) in dates]
        for state in relevant:
            selected = old['proofs'][state['proof_sha256']]
            day, symbol = pd.Timestamp(state['decision']), state['symbol']
            value = annual_net_income_snapshot(selected, index, asof=state['asof'])
            key = digest(value)
            proofs[key] = value
            states.append(dict(state, income_proof_sha256=key))
            states_count += 1
            reasons[value['reason']] += 1
            if value['value'] is not None:
                income.at[day, symbol] = float(value['value'])
            if selected['value'] is None:
                assert pd.isna(equity.at[day, symbol])
            else:
                assert float(selected['value']) == equity.at[day, symbol]
        cutoff = '2024-12-31'
        probe = next(state for state in relevant if state['decision'] == cutoff)
        selected = old['proofs'][probe['proof_sha256']]
        original = annual_net_income_snapshot(selected, index, asof=probe['asof'])
        later = sum(isinstance(row.get('filed'), str) and row['filed'] > cutoff for rows in index.values() for row in rows)
        changed = {key: [dict(row, val=10**30) if isinstance(row.get('filed'), str) and row['filed'] > cutoff else row
                         for row in rows] for key, rows in index.items()}
        past = {key: [row for row in rows if not (isinstance(row.get('filed'), str) and row['filed'] > cutoff)]
                for key, rows in index.items()}
        assert annual_net_income_snapshot(selected, changed, asof=probe['asof']) == original
        assert annual_net_income_snapshot(selected, past, asof=probe['asof']) == original
        prefixes += 1
        future_rows += later
        future_issuers += later > 0
        save(out / 'issuers' / path.name, dict(states=states, income_proofs=proofs, actual_future_rows=later))
        if number % 100 == 0:
            print('NATIVE_ROE_INPUTS', number, flush=True)
    assert states_count == 42 * 495
    fields = {'fund:annual_parent_net_income': income, 'fund:conditional_common_equity': equity}
    for key, frame in fields.items():
        frame.to_csv(out / (key.removeprefix('fund:') + '.csv'))
    nominal.to_csv(out / 'nominal.csv')
    registry = Registry()
    cohort = baseline.notna() & nominal.gt(5) & np.isfinite(nominal)
    raw = registry.compute(p['factor_id'], fields).where(cohort)
    raw.to_csv(out / 'raw.csv')
    labels.to_csv(out / 'labels.csv')
    save(HERE / 'registry_metadata.json', registry.get(p['factor_id']).meta)
    checks = []
    for end in [dates[10], dates[21], dates[34]]:
        changed = {key: value.copy() for key, value in fields.items()}
        changed['fund:annual_parent_net_income'].loc[dates > end] *= 17
        changed['fund:conditional_common_equity'].loc[dates > end] *= 3
        left = registry.compute(p['factor_id'], changed).where(cohort).loc[:end]
        right = registry.compute(p['factor_id'], {key: value.loc[:end] for key, value in fields.items()}).where(cohort.loc[:end])
        pd.testing.assert_frame_equal(raw.loc[:end], left, check_exact=True)
        pd.testing.assert_frame_equal(left, right, check_exact=True)
        checks.append(dict(cutoff=str(end.date()), actual_future_input_values_perturbed=True, Registry_prefix_exact=True))
    coverage = (raw.notna() & labels.notna()).sum(axis=1)
    save(HERE / 'input_verification.json', dict(stock_month_states=states_count, income_reasons=dict(reasons),
        known_income_cells=int(income.notna().sum().sum()), finite_scores=int(raw.notna().sum().sum()),
        negative_equity_score_cells=int((raw.notna() & equity.lt(0)).sum().sum()),
        negative_income_score_cells=int((raw.notna() & income.lt(0)).sum().sum()),
        zero_income_score_cells=int((raw.notna() & income.eq(0)).sum().sum()),
        known_by_decision={str(day.date()): int(coverage.loc[day]) for day in dates},
        raw_future_prefix_issuers=prefixes, issuers_with_actual_future_rows=future_issuers,
        actual_future_fact_rows=future_rows, Registry_prefix_checks=checks,
        prior42month_common_values_exact=True, metadata_error_issuers=0,
        new_market_financial_dividend_action_requests=0))
    finish(p, fields, raw, labels, dates, codes, registry, out)
    for path, expected in {**frozen['owner_hashes'], **frozen['input_hashes'],
                          **read(out / 'additional_input_hashes.json')}.items():
        assert sha(path) == expected, path
    save(out / 'completion.json', dict(status='complete_native_annual_income_Registry_FA', new_accounts=0, new_benches=0))


if __name__ == '__main__':
    main()
