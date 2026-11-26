"""Independent source/table/decision audit; no native input function calls."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

import pandas as pd
import exchange_calendars as xcals

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class OriginalParagraphs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.in_p = False
        self.buffer = []
        self.paragraphs = []

    def handle_starttag(self, tag, attrs):
        if tag == 'span':
            if self.depth:
                self.depth += 1
            elif dict(attrs).get('id') == 'hs_cos_wrapper_post_body':
                self.depth = 1
        if self.depth and tag == 'p':
            self.in_p = True
            self.buffer = []

    def handle_endtag(self, tag):
        if self.depth and tag == 'p':
            self.paragraphs.append(' '.join(''.join(self.buffer).split()))
            self.in_p = False
        if self.depth and tag == 'span':
            self.depth -= 1

    def handle_data(self, data):
        if self.depth and self.in_p:
            self.buffer.append(data)


def main():
    result = read(HERE / 'results_v4.json')
    assert not result['account_admission'] and result['status'] == 'native_input_support_rejected'
    forecasts = pd.read_csv(HERE / 'runtime_v4/forecast_contract.csv', dtype=str).set_index('release_id')
    known = pd.read_csv(HERE / 'runtime_v4/known_surprises.csv', dtype=str).set_index('release_id')
    audits = {r['reference_period']: r for r in read(HERE / 'runtime_v4/source_audits.json')}
    bls = read(HERE / 'runtime_v4/reused_bls_receipts.json')
    evidence, maximum_error = [], Decimal(0)
    for item in read(HERE / 'preview_capture_results.json')['receipts']:
        receipt = item['receipt']
        assert sha(receipt['path']) == receipt['sha256']
        period = item['reference_period']
        parser = OriginalParagraphs()
        parser.feed(Path(receipt['path']).read_text())
        text = ' '.join(parser.paragraphs)
        if period not in audits:
            assert period in {'2025-05', '2025-08', '2025-09'}
            assert 'estimates collected by FactSet' not in text
            continue
        first = next(paragraph for paragraph in parser.paragraphs if paragraph)
        assert first.startswith('The median estimate (year-over-year, not seasonally adjusted)')
        main = re.search(r'for the month of ([A-Za-z]+ \d{4}) is (-?[\d.]+)%\.', first)
        assert main and datetime.strptime(main[1], '%B %Y').strftime('%Y-%m') == period
        core = [p for p in parser.paragraphs if '(Core CPI) is ' in p]
        assert len(core) == 1 and 'median estimate (year-over-year, not seasonally adjusted)' in core[0]
        values = {'CPI_YOY': Decimal(main[2]),
                  'CORE_CPI_YOY': Decimal(re.search(r'\(Core CPI\) is (-?[\d.]+)%\.', core[0])[1])}
        date = datetime.fromisoformat(audits[period]['publication_date']).date()
        bound = datetime.combine(date + timedelta(days=1), datetime.min.time(),
                                  tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
        for series, forecast_value in values.items():
            identity = series + ':' + period
            row, forecast = known.loc[identity], forecasts.loc[identity]
            assert Decimal(forecast.value) == forecast_value
            assert forecast.forecast_source_id == 'FactSet' and forecast.forecast_statistic == 'median'
            assert forecast.unit == 'percent' and forecast.transformation == 'YoY' and forecast.seasonal_adjustment == 'NSA'
            assert datetime.fromisoformat(forecast.published_at) == bound
            assert datetime.fromisoformat(forecast.available_at) == bound + timedelta(hours=1)
            assert bound + timedelta(hours=1) < datetime.fromisoformat(row.published_at)
            original = bls[row.actual_source_url]
            assert sha(original['path']) == row.actual_content_sha256
            table = re.split(r'(?m)^(?:\|\s*)?Footnotes\b',
                Path(original['path']).read_text().split('Table A.', 1)[1], maxsplit=1)[0]
            label = 'All items' if series == 'CPI_YOY' else 'All items less food and energy'
            markdown = [line for line in table.splitlines() if line.startswith('| ' + label + ' |')]
            if markdown:
                assert len(markdown) == 1
                cells = markdown[0].strip('| ').split('|')[1:]
            else:
                tsv = re.findall(r'(?m)^' + re.escape(label) + r'\n\s*\n([ \t0-9.\-+]+)', table)
                assert len(tsv) == 1
                cells = tsv[0].split()
            assert len(cells) == 8
            actual = Decimal(cells[-1].strip())
            assert actual == Decimal(row.actual_value)
            difference = actual - forecast_value
            error = abs(difference - Decimal(row.surprise))
            assert error < Decimal('0.000000000000001')
            maximum_error = max(maximum_error, error)
            evidence.append(dict(release_id=identity, forecast=float(forecast_value),
                actual=float(actual), difference_percentage_points=float(difference)))
    assert len(evidence) == len(known) == len(forecasts) == 54
    actuals = pd.read_csv(HERE.parent / 'macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv')
    actuals = actuals[(actuals.series_id == 'CORE_CPI_YOY') & (actuals.release_stage == 'initial')]
    states = pd.read_csv(HERE / 'runtime_v4/core_surprise_states.csv')
    clocks = read(HERE.parent / 'financial_factor_expansion_20261105_v1/formation/decisions.json')
    native_counts = dict(known_decisions=0, hot=0, cool=0, unknown_decisions=0)
    decision_checks = []
    venue = xcals.get_calendar('XNYS', start='2023-03-01', end='2026-09-01')
    for state in states.to_dict('records'):
        original_clock = pd.Timestamp(clocks[state['decision']]['asof'])
        cutoff = venue.session_close(pd.Timestamp(state['decision']))
        assert cutoff == pd.Timestamp(state['decision_at'])
        assert original_clock == cutoff + pd.Timedelta(minutes=5)
        # Native study froze actual completed close. Original formation used+5m.
        # Audit both information sets; do not claim the timestamps are identical.
        between_actuals = (pd.to_datetime(actuals.available_at, utc=True) > cutoff) & (pd.to_datetime(actuals.available_at, utc=True) <= original_clock)
        between_forecasts = (pd.to_datetime(forecasts.available_at, utc=True) > cutoff) & (pd.to_datetime(forecasts.available_at, utc=True) <= original_clock)
        assert not between_actuals.any() and not between_forecasts.any()
        visible = actuals[(pd.to_datetime(actuals.available_at, utc=True) <= cutoff)
                          & (pd.to_datetime(actuals.published_at, utc=True) <= cutoff)]
        latest = visible.sort_values(['reference_period', 'published_at']).iloc[-1]
        assert state['release_id'] == latest.release_id
        assert state['reference_period'] == latest.reference_period
        expected_period = str(pd.Period(state['decision'], freq='M') - 1)
        assert expected_period == state['expected_reference_period']
        is_known, high = False, None
        if latest.reference_period != expected_period:
            reason = 'unknown_expected_monthly_reference'
        elif latest.release_id not in forecasts.index:
            reason = 'unknown_no_pre_release_forecast'
        else:
            forecast = forecasts.loc[latest.release_id]
            assert pd.Timestamp(forecast.available_at) < pd.Timestamp(latest.published_at)
            difference = Decimal(str(latest.value)) - Decimal(forecast.value)
            high = difference > 0
            is_known, reason = True, 'known'
        assert bool(state['state_known']) == is_known and state['status'] == reason
        if is_known:
            assert str(state['risk_high']).lower() == str(high).lower()
            native_counts['known_decisions'] += 1
            native_counts['hot' if high else 'cool'] += 1
        else:
            native_counts['unknown_decisions'] += 1
            assert pd.isna(state['risk_high'])
        decision_checks.append(dict(decision=state['decision'], expected_status=reason, known=is_known, risk_high=high,
            native_close=str(cutoff), original_formation_clock=str(original_clock)))
    assert native_counts == result['input_counts']
    threshold = read(HERE / 'economic_hypothesis_prestate.json')['input_minimum_support']
    assert threshold['known_decisions_gte'] == 32 and native_counts['known_decisions'] == 27
    assert result['new_accounts'] == result['new_benches'] == result['new_factor_analysis_calls'] == 0
    assert result['calendar_cagr'] is None and result['max_drawdown'] is None
    originals = read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for path, digest in originals.items():
        assert sha(path) == digest
    record = dict(at=datetime.now(timezone.utc).isoformat(), independent_source_rows=54,
        raw_bls_tableA_cells_checked=54, native_exchange_closes_independently_checked=42, original_close_plus5_information_sets_exact=True,
        independent_core_states=native_counts, max_decimal_difference_error=float(maximum_error),
        stock_financial_files_unchanged=len(originals), account_gate_rejection_verified=True,
        native_functions_called_by_this_verifier=0, source_rows=evidence,
        decisions=decision_checks, goal_complete=False)
    with (HERE / 'verification.json').open('x') as stream:
        json.dump(record, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')
    print(json.dumps({k: v for k, v in record.items() if k not in {'source_rows', 'decisions'}}, indent=2))


if __name__ == '__main__':
    main()
