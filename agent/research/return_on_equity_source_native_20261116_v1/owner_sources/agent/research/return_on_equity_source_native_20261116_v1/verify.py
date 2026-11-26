"""Independent raw filing/amount/quote/ratio and actual native FA readback."""
from collections import defaultdict, Counter
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from math import fsum, sqrt, isfinite
import hashlib, json, sqlite3
import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr
from common import HERE, read, save, sha, panel
from source_reference import FIELDS, point, number


def main():
    assert not (HERE / 'independent_verification.json').exists()
    p = read(HERE / 'research_protocol.json')
    f = read(HERE / 'implementation_freeze.json')
    out = HERE / 'runtime/analysis'
    for path, expected in {**f['owner_hashes'], **f['input_hashes'], **read(out / 'additional_input_hashes.json')}.items():
        assert sha(path) == expected, path
    income, equity, nominal, raw = [panel(out / name) for name in [
        'annual_parent_net_income.csv', 'conditional_common_equity.csv', 'nominal.csv', 'raw.csv']]
    base = panel(p['inputs']['baseline'])
    dates = base.index
    bridge = read(p['inputs']['parent_prepared'])['markets']['US']['bridge']
    quotes = {source['symbol']: source for source in yaml.safe_load(Path(bridge).read_text())['sources']}
    # Match the existing source inventory's original quote bytes independently.
    quote_cells = 0
    for symbol in base:
        source = quotes[symbol]
        first = pd.read_csv(source['path'], nrows=0).columns[0]
        original = pd.read_csv(source['path'], usecols=[first, 'close'], index_col=0,
                               parse_dates=True, float_precision='round_trip').close
        for day in dates:
            observed, expected = nominal.at[day, symbol], original.get(day, np.nan)
            assert pd.isna(observed) if pd.isna(expected) else observed == expected
            quote_cells += 1
    count = selected_ids = common_rows = income_rows = known_income = ratios = neg_equity = neg_income = zeros = 0
    future_rows = future_issuers = 0
    max_ratio_error = 0.0
    income_reasons = Counter()
    for path in sorted((out / 'issuers').glob('*.json')):
        record = read(path)
        old = read(Path(p['inputs']['prior_issuer_root']) / path.name)
        source = read(Path(p['inputs']['financial_source_root']) / path.name)
        facts_path = next(s for s in source['sources'] if s.endswith('/companyfacts.json'))
        meta = {}
        for original_path in source['sources']:
            if original_path == facts_path:
                continue
            obj = read(original_path)
            cols = obj['filings']['recent'] if 'filings' in obj else obj
            for i, form in enumerate(cols['form']):
                if form not in {'10-K', '10-K/A', '20-F', '20-F/A', '40-F', '40-F/A'} or cols['filingDate'][i] < '2019-01-01':
                    continue
                r = {key: cols[key][i] for key in ['accessionNumber', 'reportDate', 'filingDate', 'acceptanceDateTime']}
                r['form'] = form
                r['available'] = pd.Timestamp(r['acceptanceDateTime']) + pd.Timedelta(hours=1)
                if r['accessionNumber'] in meta:
                    assert meta[r['accessionNumber']] == r
                meta[r['accessionNumber']] = r
        gaap = read(facts_path).get('facts', {}).get('us-gaap', {})
        index = defaultdict(list)
        for tag in FIELDS + ['NetIncomeLoss']:
            for unit, rows in gaap.get(tag, {}).get('units', {}).items():
                for r in rows:
                    index[r.get('accn'), r.get('end'), r.get('form'), tag].append(dict(r, unit=unit, tag=tag))
        later = sum(isinstance(r.get('filed'), str) and r['filed'] > '2024-12-31'
                    for key, rows in index.items() if key[-1] == 'NetIncomeLoss' for r in rows)
        assert later == record['actual_future_rows']
        future_rows += later
        future_issuers += later > 0
        for state in record['states']:
            count += 1
            day, symbol = state['decision'], state['symbol']
            stamp, now = pd.Timestamp(day), pd.Timestamp(state['asof'])
            proof = record['income_proofs'][state['income_proof_sha256']]
            assert hashlib.sha256(json.dumps(proof, sort_keys=True, allow_nan=False).encode()).hexdigest() == state['income_proof_sha256']
            prior = old['proofs'][state['proof_sha256']]
            candidates = [r for r in meta.values() if r['available'] <= now and r['reportDate'] <= day and r['filingDate'] <= day]
            ni = ceq = None
            reason = 'no_selected_annual'
            if candidates:
                selected_ids += 1
                selected = max(candidates, key=lambda r: (r['reportDate'], r['available'], r['accessionNumber']))
                for key, name in [('accession', 'accessionNumber'), ('period_end', 'reportDate'), ('filed', 'filingDate'), ('form', 'form')]:
                    assert prior[key] == proof[key] == selected[name]
                assert pd.Timestamp(proof['available_at']) == selected['available']
                if selected['form'] not in {'10-K', '10-K/A'} or now - selected['available'] > pd.Timedelta(days=550):
                    reason = 'unsupported_or_unavailable_selected_annual'
                else:
                    fields = []
                    for tag in FIELDS:
                        status, amount, rows = point(index[selected['accessionNumber'], selected['reportDate'], selected['form'], tag], tag, selected, now)
                        assert prior['fields'][tag]['status'] == status
                        common_rows += len(rows)
                        fields.append((status, amount))
                    direct, parent, issued, par, outstanding, liquidation = fields
                    derived = parent[1] if all(v[0] == 'known' for v in [parent, issued, par]) and issued[1] == par[1] == 0 and all(v[0] == 'missing' or v[0] == 'known' and v[1] == 0 for v in [outstanding, liquidation]) else None
                    if direct[0] == 'known' and (derived is None or direct[1] == derived):
                        ceq = direct[1]
                    elif direct[0] == 'missing' and derived is not None:
                        ceq = derived
                    candidates_ni = index[selected['accessionNumber'], selected['reportDate'], selected['form'], 'NetIncomeLoss']
                    visible = []
                    invalid = False
                    for row in candidates_ni:
                        try:
                            if not row.get('filed') or date.fromisoformat(row['filed']) > now.date() or not row.get('start'):
                                continue
                            length = (date.fromisoformat(row['end']) - date.fromisoformat(row['start'])).days + 1
                            if 330 <= length <= 400:
                                visible.append(row)
                        except (TypeError, ValueError):
                            invalid = True
                            break
                    usd = [r for r in visible if r['unit'] == 'USD']
                    nums = [number(r.get('val')) for r in usd]
                    if invalid:
                        reason = 'invalid_annual_income_period'
                    elif not visible:
                        reason = 'missing_literal_annual_net_income'
                    elif not usd:
                        reason = 'wrong_income_unit'
                    elif len({r['start'] for r in usd}) != 1:
                        reason = 'conflicting_annual_start'
                    elif any(v is None or r['filed'] != selected['filingDate'] for r, v in zip(usd, nums)):
                        reason = 'invalid_value_or_filing_date'
                    elif len(set(nums)) != 1:
                        reason = 'conflicting_annual_net_income'
                    elif not isfinite(float(nums[0])) or float(nums[0]) == 0 and nums[0] != 0:
                        reason = 'unrepresentable_annual_net_income'
                    else:
                        ni, reason = nums[0], 'same_selected_annual_literal_net_income'
                    income_rows += len(usd)
                    assert proof['source_rows'] == ([] if invalid else usd)
            assert proof['reason'] == reason, (path.name, day, proof['reason'], reason)
            income_reasons[reason] += 1
            assert pd.isna(income.at[stamp, symbol]) if ni is None else float(ni) == income.at[stamp, symbol] and Decimal(proof['value']) == ni
            assert pd.isna(equity.at[stamp, symbol]) if ceq is None else float(ceq) == equity.at[stamp, symbol]
            known_income += ni is not None
            price = nominal.at[stamp, symbol]
            allowed = ni is not None and ceq is not None and ceq != 0 and np.isfinite(price) and price > 5 and pd.notna(base.at[stamp, symbol])
            if allowed:
                expected = float(ni / ceq)
                allowed = isfinite(expected)
            observed = raw.at[stamp, symbol]
            if not allowed:
                assert pd.isna(observed)
            else:
                error = abs(expected - observed)
                assert error <= max(1e-12, abs(expected) * 1e-12)
                max_ratio_error = max(max_ratio_error, error)
                ratios += 1
                neg_equity += ceq < 0
                neg_income += ni < 0
                zeros += ni == 0
    assert count == quote_cells == 20790
    assert ratios == int(raw.notna().sum().sum())
    screen = read(HERE / 'screen_results.json')
    ic_rows = nav_points = 0
    max_ic = max_nav = 0.0
    summaries = []
    for split, summary in screen['summaries'].items():
        folder = out / 'diagnostics' / split
        factor = pd.read_csv(folder / 'factor.csv', index_col=0, parse_dates=True)
        labels = pd.read_csv(folder / 'returns.csv', index_col=0, parse_dates=True)
        ic, nav = panel(folder / 'analysis/ic_series.csv'), panel(folder / 'analysis/group_equity.csv')
        running, values = np.ones(5), []
        for day in factor.index:
            shared = [s for s in factor if np.isfinite(factor.at[day, s]) and np.isfinite(labels.at[day, s])]
            correlation = spearmanr([factor.at[day, s] for s in shared], [labels.at[day, s] for s in shared]).statistic
            error = abs(float(ic.loc[day].iloc[0]) - correlation)
            assert error < 1e-12
            max_ic = max(max_ic, error)
            ic_rows += 1
            values.append(correlation)
            ordered = sorted(shared, key=lambda s: factor.at[day, s])
            groups = [[] for _ in range(5)]
            for rank, symbol in enumerate(ordered, 1):
                groups[min(4, max(0, (5 * (rank - 1) - 1) // (len(ordered) - 1)))].append(symbol)
            running *= 1 + np.array([fsum(float(labels.at[day, s]) for s in group) / len(group) for group in groups])
            error = float(np.max(np.abs(running - nav.loc[day].to_numpy())))
            assert error < 1e-12
            max_nav = max(max_nav, error)
            nav_points += 5
        mean = fsum(values) / len(values)
        std = sqrt(fsum((v - mean) ** 2 for v in values) / (len(values) - 1))
        expected = dict(ic_mean=round(mean, 6), ic_std=round(std, 6), ir=round(mean / std, 4),
                        ic_positive_ratio=round(sum(v > 0 for v in values) / len(values), 4), ic_count=len(values))
        assert expected == summary
        summaries.append(dict(split=split, exact_native_summary_match=True))
    artifact = read(out / 'sdm_registration.json')['artifact']
    with closing(sqlite3.connect((out / 'sdm/strategy_store.db').as_uri() + '?mode=ro', uri=True)) as db:
        status, horizon = db.execute('SELECT status,decay_horizon FROM artifacts WHERE id=?', (artifact['id'],)).fetchone()
        benches = db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    assert horizon == 252 and benches == 0
    if not screen['conditional_account_admission']:
        assert status == 'disabled'
    for path, expected in {**f['owner_hashes'], **f['input_hashes'], **read(out / 'additional_input_hashes.json')}.items():
        assert sha(path) == expected, path
    save(HERE / 'independent_verification.json', dict(stock_month_states=count,
        selected_filing_identity_checks=selected_ids, original_quote_cells=quote_cells,
        common_source_rows_checked=common_rows, income_source_rows_checked=income_rows,
        known_income_cells=known_income, income_reasons=dict(income_reasons),
        independent_Decimal_ratios=ratios, max_ratio_error=max_ratio_error,
        negative_equity_score_cells=neg_equity, negative_income_score_cells=neg_income,
        zero_income_score_cells=zeros, actual_future_fact_rows=future_rows,
        issuers_with_actual_future_rows=future_issuers, actual_IC_rows=ic_rows,
        actual_group_NAV_points=nav_points, max_IC_error=max_ic, max_NAV_error=max_nav,
        independent_summary_checks=summaries, actual_SQLite_status=status,
        actual_bench_rows=benches, registration_decay_horizon=horizon,
        no_independent_account_engine=True, goal_complete=False))
    print('VERIFIED_ROE', count, ratios, ic_rows, nav_points, status, benches, flush=True)


if __name__ == '__main__':
    main()
