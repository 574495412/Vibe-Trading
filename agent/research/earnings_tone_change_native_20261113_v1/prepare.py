"""Full inputs -> native Registry/combination/factor_analysis -> account bridge.

No portfolio simulator. Prepared scores are not financial account evidence.
"""
from copy import deepcopy
import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.quantlib.frozen_finbert import file_sha
from src.tools.factor_analysis_tool import FactorAnalysisTool

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision='round_trip')


def compute_scores(baseline, raw):
    """Native explicit fixed weights; identical eligibility and missing fallback."""
    rank = baseline.rank(axis=1, pct=True)
    result = {'baseline': baseline}
    for policy, component in [('text_blend', raw), ('text_neutral', raw * 0)]:
        composite = combine_factors(
            {'baseline': rank, 'text': component.rank(axis=1, pct=True)}, method='explicit',
            weights={'baseline': .75, 'text': .25}, standardize=False).composite
        result[policy] = composite.where(raw.notna(), rank).where(baseline.notna())
        pd.testing.assert_frame_equal(result[policy].notna(), baseline.notna(), check_exact=True)
    return result


def execution_protocol(validation):
    """Translate frozen rules to the existing native lifecycle runner's schema."""
    result = deepcopy(validation)
    contract = validation['account_contract']
    result.update(
        cohorts={'recent': dict(market='US', prepared_input='inputs_recent', score_policy='baseline',
            budget=1., top_k=contract['top_k'], start=contract['start'], end=contract['end'],
            capital=contract['initial_cash'], replay_split='2025-01-01', decisions=42,
            policies=list(validation['policies']))},
        native_account_horizons=['monthly'], claim_scenarios=['zero'], replacement_limit=contract['drop_limit'],
        policy_overrides={}, references=[
            'https://www.federalreserve.gov/pubs/ifdp/2008/951/ifdp951.pdf',
            'https://huggingface.co/ProsusAI/finbert/tree/54bddcea2cca580dd1df6a88d33242dcf4c61a71',
            'https://www.sec.gov/search-filings/edgar-application-programming-interfaces'],
        return_basis=contract['return_basis'])
    return result


def main():
    from build_inputs import require_complete_inputs
    require_complete_inputs()
    validation = read(HERE / 'validation_protocol.json')
    receipt = read(HERE / 'runtime/inputs/receipt.json')
    for path, digest in receipt['dependencies'].items():
        assert file_sha(Path(path)) == digest, path
    parent = read(validation['parent_prepared'])['markets']['US']
    item = deepcopy(parent)
    for path, digest in item['input_hashes'].items():
        assert file_sha(Path(path)) == digest, path
    dates = pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
    prices = panel(validation['price_label_path'])
    codes = prices.columns
    tone = pd.DataFrame(np.nan, index=dates, columns=codes)
    current_tone = tone.copy()
    previous_tone = tone.copy()
    for row in read(HERE / 'runtime/inputs/snapshots.json'):
        assert row['symbol'] in codes and pd.Timestamp(row['decision']) in dates
        at = (pd.Timestamp(row['decision']), row['symbol'])
        current_tone.at[at] = row['current_tone'] if row['current_tone'] is not None else np.nan
        previous_tone.at[at] = row['previous_tone'] if row['previous_tone'] is not None else np.nan
    tone = current_tone - previous_tone
    bridge = yaml.safe_load(Path(item['bridge']).read_text())
    baseline = tone.copy() * np.nan
    for source in bridge['sources']:
        if source['symbol'] in codes:
            baseline[source['symbol']] = panel(source['path']).score_monthly_baseline.reindex(dates)
    registry = Registry()
    factor_id = validation['factor_ids'][0]
    raw = registry.compute(factor_id, {'close': prices.reindex(dates), 'current_earnings_tone': current_tone, 'previous_earnings_tone': previous_tone}).where(baseline.notna())
    expected = tone.where(baseline.notna() & prices.reindex(dates).notna())
    pd.testing.assert_frame_equal(raw, expected, check_exact=True)
    scores = compute_scores(baseline, raw)
    diagnostics = {factor_id: raw, 'matched_coverage_baseline': baseline.where(raw.notna()), **scores}
    labels_path = Path(validation['parent_prepared']).parent / 'labels.csv'
    labels = panel(labels_path)
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    out = HERE / 'runtime/inputs_recent'
    out.mkdir(exist_ok=False)
    for name, value in {**diagnostics, 'raw_change': tone, 'current_tone': current_tone, 'previous_tone': previous_tone, 'labels': labels}.items():
        value.to_csv(out / (name + '.csv'))
    calls = []
    for split, index in [('all', dates), ('first_half', dates[:21]), ('second_half', dates[21:])]:
        folder = out / 'diagnostics' / split
        folder.mkdir(parents=True)
        labels.reindex(index).to_csv(folder / 'returns.csv')
        for name, value in diagnostics.items():
            value.reindex(index).where(labels.reindex(index).notna()).to_csv(folder / (name + '.csv'))
            result = json.loads(FactorAnalysisTool().execute(
                factor_csv=str(folder / (name + '.csv')), return_csv=str(folder / 'returns.csv'),
                output_dir=str(folder / name), n_groups=5))
            calls.append(dict(split=split, factor=name, result=result))
            save(out / 'factor_receipts.json', calls)
            assert result['status'] == 'ok', result
    assert len(calls) == 15

    # Reuse the existing native filing endpoint-input owner and Registry factor,
    # rather than inventing a second definition of the price-response alpha.
    owner_path = HERE.parent / 'topk_dropout_native_20261106_v1/filing_response.py'
    spec = importlib.util.spec_from_file_location('frozen_filing_input_owner', owner_path)
    owner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(owner)
    spy_source, = [s for s in bridge['sources'] if s['symbol'] == 'SPY.US']
    spy = panel(spy_source['path']).close
    filing = registry.compute('core_filing_response_excess_return', owner.window_panels(
        prices, spy, baseline, read(validation['event_manifest'])))
    old_news_path = HERE.parent / 'company_news_daily_native_20261112_v1/runtime/inputs_recent/raw_tone.csv'
    old_level_path = Path(validation['parent_text_study']) / 'runtime/inputs_recent/core_earnings_text_tone.csv'
    correlations = pd.DataFrame({
        name: raw.corrwith(value, axis=1, method='spearman').replace([np.inf, -np.inf], np.nan)
        for name, value in {'baseline': baseline, 'existing8Kresponse': filing, 'existingGDELTtone': panel(old_news_path), 'existingFinBERTlevel': panel(old_level_path)}.items()})
    correlations.to_csv(out / 'raw_factor_correlations.csv')

    fields = {name: 'score_monthly_' + name for name in ('text_blend', 'text_neutral')}
    entries = []
    for old in bridge['sources']:
        dest = out / (old['symbol'] + '.csv')
        with open(old['path'], newline='') as a, dest.open('w', newline='') as b:
            reader = csv.DictReader(a)
            assert not set(fields.values()) & set(reader.fieldnames)
            writer = csv.DictWriter(b, fieldnames=reader.fieldnames + list(fields.values()))
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                for policy, field in fields.items():
                    value = scores[policy].at[day, old['symbol']] if day in dates and old['symbol'] in codes else np.nan
                    row[field] = repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'], newline='') as a, dest.open(newline='') as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == v for k, v in before.items())
        entry = deepcopy(old)
        entry['path'] = str(dest)
        entry['columns'].update({field: field for field in fields.values()})
        entries.append(entry)
    target = out / 'data_bridge.yaml'
    target.write_text(yaml.safe_dump({'sources': entries}, sort_keys=False))
    (out / 'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    budget = pd.read_csv(item['budget_path'], float_precision='round_trip')
    for name in scores:
        budget[name] = budget.adaptive
    budget.to_csv(out / 'budget_schedule.csv', index=False)
    item.update(bridge=str(target), bridge_sha256=file_sha(target), base_config=str(out / 'base_config.json'),
        base_config_sha256=file_sha(out / 'base_config.json'), budget_path=str(out / 'budget_schedule.csv'),
        budget_sha256=file_sha(out / 'budget_schedule.csv'), input_hashes={e['path']: file_sha(Path(e['path'])) for e in entries})
    dependencies = dict(receipt['dependencies'])
    for path in [labels_path, owner_path, old_news_path, Path(spy_source['path']),
                 HERE / 'runtime/inputs/receipt.json', HERE / 'runtime/inputs/snapshots.json',
                 HERE / 'validation_protocol.json', old_level_path, out / 'budget_schedule.csv'] + list(HERE.glob('*.py')):
        dependencies[str(path)] = file_sha(path)
    save(out / 'protocol.json', execution_protocol(validation))
    dependencies[str(out / 'protocol.json')] = file_sha(out / 'protocol.json')
    save(out / 'prepared.json', dict(cohort='recent', protocol_sha256=file_sha(HERE / 'validation_protocol.json'),
                                    source_and_input_hashes=dependencies, markets={'US': item}))
    save(HERE / 'screen_summary.json', dict(native_factor_analysis_calls=len(calls), diagnostic_results=calls,
        finite_stock_months=int(raw.notna().sum().sum()), unknown_eligible_stock_months=int((raw.isna() & baseline.notna()).sum().sum()),
        raw_factor_correlations={k: float(correlations[k].mean()) if correlations[k].notna().any() else None for k in correlations},
        old_quote_and_score_strings_preserved=True, eligibility_and_adaptive_budgets_unchanged=True,
        historical_first_seen_certified=False, native_accounts=0, goal_complete=False))


if __name__ == '__main__':
    main()
