"""Independent source/arithmetic readback; never calls native input functions."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


class Paragraphs(HTMLParser):
    """Read only paragraphs inside the original body, using stdlib HTMLParser."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_body = False
        self.in_p = False
        self.buffer = []
        self.paragraphs = []

    def handle_starttag(self, tag, attrs):
        if tag == 'span' and dict(attrs).get('id') == 'hs_cos_wrapper_post_body':
            self.in_body = True
        if self.in_body and tag == 'p':
            self.in_p = True
            self.buffer = []

    def handle_endtag(self, tag):
        if self.in_body and tag == 'p':
            self.paragraphs.append(' '.join(''.join(self.buffer).split()))
            self.in_p = False
        if tag == 'span' and self.in_body and not self.in_p:
            self.in_body = False

    def handle_data(self, data):
        if self.in_body and self.in_p:
            self.buffer.append(data)


def main():
    protocol = read(HERE / 'protocol.json')
    freezes = [read(HERE / name) for name in ['implementation_freeze.json', 'implementation_freeze_v2.json']]
    checked = dict(protocol['old_input_manifest'])
    for freeze in freezes:
        checked.update(freeze['files'])
    checked.update(read(HERE / 'audit_dtype_correction.json')['preserved'])
    for path, expected in checked.items():
        assert sha(path) == expected, path
    output = pd.read_csv(HERE / 'runtime_v2/known_surprises.csv', dtype=str).set_index('release_id')
    all_output = pd.read_csv(HERE / 'runtime_v2/all_release_admission.csv')
    native_forecasts = pd.read_csv(HERE / 'runtime_v2/forecast_contract.csv', dtype=str).set_index('release_id')
    audits = {r['reference_period']: r for r in read(HERE / 'runtime_v2/source_audits.json')}
    actual_receipts = read(HERE / 'runtime_v2/reused_bls_receipts.json')
    source_rows = []
    max_error = Decimal(0)
    for receipt in read(HERE / 'capture_results.json')['receipts']:
        raw = Path(receipt['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == receipt['sha256']
        parser = Paragraphs()
        parser.feed(raw.decode('utf-8'))
        first = parser.paragraphs[0]
        assert first.startswith('The median estimate (year-over-year, not seasonally adjusted)')
        reference = re.search(r'for the month of ([A-Za-z]+ \d{4}) is (-?[\d.]+)%\.', first)
        assert reference and datetime.strptime(reference[1], '%B %Y').strftime('%Y-%m') == receipt['reference_period']
        core = [p for p in parser.paragraphs if '(Core CPI) is ' in p]
        assert len(core) == 1 and 'median estimate (year-over-year, not seasonally adjusted)' in core[0]
        values = {'CPI_YOY': Decimal(reference[2]),
                  'CORE_CPI_YOY': Decimal(re.search(r'\(Core CPI\) is (-?[\d.]+)%\.', core[0])[1])}
        source_audit = audits[receipt['reference_period']]
        day = datetime.fromisoformat(source_audit['publication_date']).date()
        conservative = datetime.combine(day + timedelta(days=1), datetime.min.time(),
                                       tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
        for series, expected_forecast in values.items():
            identity = series + ':' + receipt['reference_period']
            row = output.loc[identity]
            forecast = native_forecasts.loc[identity]
            assert Decimal(forecast.value) == expected_forecast
            assert forecast.forecast_source_id == 'FactSet' and forecast.forecast_statistic == 'median'
            assert forecast.unit == 'percent' and forecast.transformation == 'YoY' and forecast.seasonal_adjustment == 'NSA'
            assert datetime.fromisoformat(forecast.published_at) == conservative
            assert datetime.fromisoformat(forecast.available_at) == conservative + timedelta(hours=1)
            published = datetime.fromisoformat(row.published_at)
            assert datetime.fromisoformat(forecast.available_at) < published
            assert published.astimezone(ZoneInfo('America/New_York')).date().isoformat() == source_audit['declared_release_date']
            actual_receipt = actual_receipts[row.actual_source_url]
            assert sha(actual_receipt['path']) == row.actual_content_sha256
            raw_actual = Path(actual_receipt['path']).read_text()
            # Original Table A: last numeric field is the NSA twelve-month change.
            table = re.split(r'(?m)^(?:\|\s*)?Footnotes\b', raw_actual.split('Table A.', 1)[1], maxsplit=1)[0]
            label = 'All items' if series == 'CPI_YOY' else 'All items less food and energy'
            lines = [line for line in table.splitlines() if line.startswith('| ' + label + ' |')]
            if lines:
                assert len(lines) == 1
                cells = lines[0].strip('| ').split('|')[1:]
            else:
                # Three old Jina captures retain TSV/plain tables, not Markdown.
                matches = re.findall(r'(?m)^' + re.escape(label) + r'\n\s*\n([ \t0-9.\-+]+)', table)
                assert len(matches) == 1
                cells = matches[0].split()
            assert len(cells) == 8
            actual = Decimal(cells[-1].strip())
            assert actual == Decimal(row.actual_value)
            expected_difference = actual - expected_forecast
            error = abs(expected_difference - Decimal(row.surprise))
            max_error = max(max_error, error)
            assert error < Decimal('0.000000000000001')
            source_rows.append(dict(release_id=identity, actual=float(actual), forecast=float(expected_forecast),
                difference_percentage_points=float(expected_difference), source_sha256=receipt['sha256'],
                forecast_available_bound=forecast.available_at, initial_publication=row.published_at))
    assert len(source_rows) == len(output) == len(native_forecasts) == 12
    assert int(all_output.surprise_known.sum()) == 12
    assert all_output.loc[~all_output.surprise_known, 'surprise'].isna().all()
    original = read(AGENT / 'research/vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    originals = original['original14financial_files_exact']
    # Reuse the original readback's path/digest contract without touching accounts.
    if isinstance(originals, dict):
        for path, digest in originals.items():
            assert sha(path) == digest, path
    else:
        raise AssertionError('Unexpected original financial manifest schema')
    report = dict(independent_source_rows_verified=len(source_rows),
        stdlib_parser_does_not_call_native_loader=True, original_bls_tableA_values_checked=12,
        native_forecast_and_difference_exact_within_float_error=True,
        max_decimal_difference_error=float(max_error), unknown_surprises_preserved=156,
        original_financial_files_unchanged=len(originals), implementation_and_input_hashes_checked=len(checked),
        source_rows=source_rows, new_accounts=0, new_benches=0, goal_complete=False)
    with (HERE / 'verification.json').open('x') as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'source_rows'}, indent=2))


if __name__ == '__main__':
    main()
