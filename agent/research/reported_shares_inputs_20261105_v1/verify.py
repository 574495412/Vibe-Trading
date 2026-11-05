"""Independently verify reported-share selection and valuation-proxy arithmetic."""
from collections import Counter
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import json
import math
import pandas as pd
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'broad_universe_source_audit_20261105_v1'


def run():
    p = read(HERE / 'protocol.json'); manifest = read(HERE / 'input_manifest.json')
    for path, expected in (p['sources'] | p['code'] | manifest['sources']).items():
        assert sha(path) == expected, path
    assert sha(HERE / 'features.json') == manifest['features_sha256']
    output = read(HERE / 'features.json')
    old = read(HERE.parent / 'trend_structure_combinations_20261105_v1/formation/decisions.json')
    units = HERE.parent / 'broad_price_units_20261105_v1'
    quotes = pd.read_parquet(units / 'nominal_price_candidates.parquet').set_index(['historical_symbol', 'date'])
    volume = pd.read_parquet(units / 'release_subset.parquet', columns=['ticker', 'date', 'volume'])
    volume['date'] = volume['date'].dt.strftime('%Y-%m-%d'); volume = volume.set_index(['ticker', 'date'])
    history = read(units / 'normalization_plan.json')['adjustment_histories_as_published']
    event_leads = read(units / 'action_leads.json')['events']
    # Session mapping is independently obtained from XNYS, not from the builder's saved events.
    import exchange_calendars as xcals
    sessions = xcals.get_calendar('XNYS', start='2020-01-01', end='2027-01-01').sessions
    counts, sources_seen = Counter(), set()
    for cik, symbols in p['issuer_members'].items():
        folder = SOURCE / 'sec_raw' / cik; sub = read(folder / 'submissions.json')
        frames = [pd.DataFrame(sub['filings']['recent'])]
        for item in sub['filings'].get('files', []):
            if item['filingTo'] >= '2020-01-01' and item['filingFrom'] <= '2026-09-30':
                frames.append(pd.DataFrame(read(folder / item['name'])))
        metadata = pd.concat(frames, ignore_index=True).drop_duplicates('accessionNumber')
        metadata = metadata[metadata['form'].isin(p['forms']) & metadata['reportDate'].ne('')].copy()
        metadata['known'] = pd.to_datetime(metadata['acceptanceDateTime'], utc=True) + pd.Timedelta(hours=1)
        metadata = metadata.sort_values(['reportDate', 'known', 'accessionNumber'])
        facts = read(folder / 'companyfacts.json')['facts'].get('dei', {}).get('EntityCommonStockSharesOutstanding', {}).get('units', {}).get('shares', [])
        annuals = read(SOURCE / 'financial_coverage' / (cik + '.json'))
        for day, by_issuer in output.items():
            row = by_issuer[cik]; actual = row['reported_shares']; at = pd.Timestamp(row['asof'])
            eligible = metadata[metadata['known'] <= at]
            reason, expected_value, observation = 'no_available_report', None, None
            if not eligible.empty:
                report = eligible.iloc[-1]; acc = report['accessionNumber']; sources_seen.add((cik, acc))
                assert actual['accession'] == acc and pd.Timestamp(actual['available_at']) == report['known']
                points = [f for f in facts if f.get('accn') == acc and f.get('start') is None]
                reason = 'latest_report_has_no_entitywide_DEI_shares'
                if points:
                    if any(not f.get('end') or not report['reportDate'] <= f['end'] <= report['filingDate'] or f.get('form') != report['form'] for f in points):
                        reason = 'invalid_cover_date_or_form'
                    else:
                        observation = sorted(f['end'] for f in points)[-1]
                        values = set(str(Decimal(str(f['val'])).normalize()) for f in points if f['end'] == observation)
                        if len(values) != 1:
                            reason = 'conflicting_or_invalid_shares'
                        else:
                            value = Decimal(next(iter(values)))
                            age = (date.fromisoformat(day) - date.fromisoformat(observation)).days
                            if not value.is_finite() or value <= 0 or value % 1 != 0:
                                reason = 'conflicting_or_invalid_shares'
                            elif age < 0 or age > p['share_freshness_days_since_observation']:
                                reason = 'stale_or_future_share_observation'
                            else:
                                reason, expected_value = None, value
                                assert actual['age_days'] == age and actual['observation_date'] == observation
                assert row['asof'] == old[day]['asof']
            assert actual['reason'] == reason
            assert (actual['status'] == 'AVAILABLE_REPORTED_SHARES') == (expected_value is not None)
            if expected_value is not None: assert Decimal(actual['value']) == expected_value
            counts['share_states_verified'] += 1
            rolled_reason = reason
            if len(symbols) != 1:
                rolled_reason = 'multiple_listed_classes'
            elif expected_value is not None:
                for event in event_leads:
                    if event['symbol'] != symbols[0] or event['date'] > day: continue
                    session = sessions[sessions >= pd.Timestamp(event['date'])][0].date().isoformat()
                    if session < observation or session > day: continue
                    if session == observation:
                        rolled_reason = 'share_observation_on_action_date_clock_unknown'; break
                    entries = [e for e in history[symbols[0]] if e['date'] == event['date']]
                    ratio = Decimal(entries[0]['numerator']) / Decimal(entries[0]['denominator']) if len(entries) == 1 else None
                    if ratio is None or ratio < 2 or ratio % 1 != 0:
                        rolled_reason = 'nonsimple_action_since_share_observation'; break
                    expected_value *= ratio
                if rolled_reason is None: assert Decimal(row['rolled_shares']['value']) == expected_value
            expected_reason = old[day]['issuer_states'][cik]['lifecycle_exclusion'] or rolled_reason
            market = None
            if expected_reason is None:
                quote = quotes.loc[(symbols[0], day)] if (symbols[0], day) in quotes.index else None
                v = volume.loc[(quote['package_label'], day), 'volume'] if quote is not None else None
                close = float(quote['nominal_candidate_close']) if quote is not None else None
                if close is None or not math.isfinite(close) or close <= 0 or v is None or not math.isfinite(v) or v <= 0:
                    expected_reason = 'missing_or_untradeable_nominal_quote'
                else:
                    assert Decimal(row['nominal_quote']) == Decimal(str(close))
                    market = expected_value * Decimal(str(close))
            assert row['market_proxy_unknown_reason'] == expected_reason, (day, cik, expected_reason)
            assert (row['market_value_proxy'] is None) == (market is None)
            if market is not None:
                assert Decimal(row['market_value_proxy']) == market
                counts['market_proxies_verified'] += 1
            state = annuals['states'][day]; annual = annuals['annual_records'].get(state.get('accession'))
            expected_yields = dict.fromkeys(['OCFY', 'FCFY'])
            if annual and state['status'] != 'UNKNOWN' and not annual['annual_start_conflict']:
                available = datetime.fromisoformat(annual['available_at'])
                assert available <= at.to_pydatetime() and (at.to_pydatetime() - available).days <= 550
                values = {}
                for key in ['cfo', 'capex']:
                    field = annual['fields'].get(key, {})
                    if (field.get('status') != 'AVAILABLE' or field.get('unit') != 'USD'
                            or field.get('end') != annual['period_end']
                            or field.get('start') != annual['annual_start']): continue
                    assert 330 <= (date.fromisoformat(field['end']) - date.fromisoformat(field['start'])).days + 1 <= 400
                    assert field['source_rows'] and all(f['accn'] == annual['accession'] for f in field['source_rows'])
                    values[key] = Decimal(field['value'])
                if market is not None and 'cfo' in values:
                    expected_yields['OCFY'] = values['cfo'] / market
                    if 'capex' in values and values['capex'] >= 0:
                        expected_yields['FCFY'] = (values['cfo'] - values['capex']) / market
            for key, value in expected_yields.items():
                assert (row['values'][key] is None) == (value is None)
                if value is not None: assert Decimal(row['values'][key]) == value
                counts['yield_values_or_unknowns_verified'] += 1
    for day, rows in output.items():
        assert len(rows) == 500
        for symbol in p['unlinked_labels_retained']:
            assert rows['UNLINKED:' + symbol]['market_value_proxy'] is None
            assert all(v is None for v in rows['UNLINKED:' + symbol]['values'].values())
    save(HERE / 'verification.json', {'status': 'PASS_INDEPENDENT_REPORTED_SHARE_AND_YIELD_INPUT_ARITHMETIC',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'counts': dict(counts),
        'distinct_selected_filings': len(sources_seen), 'code_sha256': sha(__file__),
        'input_manifest_sha256': sha(HERE / 'input_manifest.json'),
        'original_all_period_filing_authentication_or_exact_current_market_equity_implied': False,
        'new_portfolio_returns_computed': False, 'orders_enabled': False})
    print(dict(counts))


if __name__ == '__main__': run()
