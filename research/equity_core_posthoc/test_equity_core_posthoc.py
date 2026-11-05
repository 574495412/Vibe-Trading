"""Causality and accounting boundary checks for the historical stock diagnostic."""
import copy
import hashlib
import json
import pandas as pd
import pytest
from research.equity_core_posthoc import run


def test_filing_must_use_same_accession_year_and_currency():
    def observation(value, *, accession='a', start='2022-01-01', end='2022-12-31'):
        row = {'accn': accession, 'end': end, 'val': value}
        if start is not None: row['start'] = start
        return row
    def tag(items): return {'units': {'USD': items}}
    company = {'facts': {'us-gaap': {
        'NetCashProvidedByUsedInOperatingActivities': tag([observation(10)]),
        'NetIncomeLoss': tag([observation(3)]),
        'Assets': tag([observation(100, start=None)])}}}
    assert run.values_for_filing(company, 'a', '2022-12-31')['cfo'] == 10
    company['facts']['us-gaap']['NetIncomeLoss'] = tag([observation(3, accession='other')])
    assert run.values_for_filing(company, 'a', '2022-12-31') is None
    company['facts']['us-gaap']['NetIncomeLoss'] = tag([observation(3, start='2022-04-01')])
    assert run.values_for_filing(company, 'a', '2022-12-31') is None


def test_future_prices_and_later_filings_do_not_change_previous_results(tmp_path, monkeypatch):
    symbols, ids, annual, cal, prices = run.inputs()
    original, _ = run.score_panels(symbols, ids, annual, cal, prices)
    changed_prices = {s: f.copy() for s, f in prices.items()}
    cutoff = pd.Timestamp('2024-02-01')
    for frame in changed_prices.values():
        frame.loc[cutoff:, ['open', 'close']] *= 1.7
    changed_annual = copy.deepcopy(annual)
    for filing in changed_annual:
        if pd.Timestamp(filing['available_at']) >= cutoff.tz_localize('UTC'):
            filing['gross_profitability'] = 10_000.0
    # Mutate actual companyfacts only for a filing unavailable at the cutoff.
    filing = next(x for x in annual if cutoff.tz_localize('UTC') <= pd.Timestamp(x['available_at'])
                  < pd.Timestamp('2024-06-01', tz='UTC'))
    cik, accession = filing['cik'], filing['accession']
    source_root = run.PIT
    raw = tmp_path / 'raw'
    raw.mkdir()
    for file in (source_root / 'raw').iterdir():
        if not file.name.startswith(f'CIK{cik}-facts.json'):
            (raw / file.name).symlink_to(file.resolve())
    source = source_root / 'raw' / f'CIK{cik}-facts.json'
    company = json.loads(source.read_text())
    changed_values = 0
    for tag_name, tag in company.get('facts', {}).get('us-gaap', {}).items():
        if tag_name != 'NetCashProvidedByUsedInOperatingActivities':
            continue
        for value in tag.get('units', {}).get('USD', []):
            if value.get('accn') == accession:
                value['val'] *= 2
                changed_values += 1
    assert changed_values > 0
    replacement = raw / source.name
    replacement.write_text(json.dumps(company))
    receipt = json.loads(source.with_name(source.name + '.receipt.json').read_text())
    receipt['sha256'] = hashlib.sha256(replacement.read_bytes()).hexdigest()
    replacement.with_name(replacement.name + '.receipt.json').write_text(json.dumps(receipt))
    monkeypatch.setattr(run, 'PIT', tmp_path)
    changed_filing_only, _ = run.score_panels(symbols, ids, annual, cal, prices)
    assert not original['negaccr'].loc[cutoff.tz_localize('UTC'):].equals(
        changed_filing_only['negaccr'].loc[cutoff.tz_localize('UTC'):])
    modified, _ = run.score_panels(symbols, ids, changed_annual, cal, changed_prices)
    previous = cutoff.tz_localize('UTC') - pd.Timedelta(nanoseconds=1)
    for factor in original:
        pd.testing.assert_frame_equal(original[factor].loc[:previous], modified[factor].loc[:previous], check_exact=True)
    for factor in original:
        args = (symbols, cal)
        _, nav1, trades1, _ = run.account(*args, prices, original, factor, .0015)
        _, nav2, trades2, _ = run.account(*args, changed_prices, modified, factor, .0015)
        assert [x for x in nav1 if x['day'] < '2024-02-01'] == [x for x in nav2 if x['day'] < '2024-02-01']
        assert [x for x in trades1 if x['day'] < '2024-02-01'] == [x for x in trades2 if x['day'] < '2024-02-01']
