from pathlib import Path

import pandas as pd
import pytest

from backtest.loaders.econoday_weekly_consensus import parse_weekly_cpi_candidates
from backtest.loaders.macro_surprises import admit_macro_surprises, FORECAST_FIELDS


ROOT = Path(__file__).resolve().parents[1] / 'research/econoday_consensus_probe_native_20261112_v1'
URL = 'https://fidelity.econoday.com/byshoweventarticle?cust=fidelityFIPlus&fid=579802&lid=0&year=2023'


def example():
    return b'''<html><p>Global Economics - May 5, 2023</p>
    <p>US CPI for April (Wed 1230 GMT; Wed 0830 EDT)</p>
    <p>Consensus Forecast, Year over Year: 99.0%</p>
    <p>Looking Ahead: Week of May 8 to May 12 (all days local)</p>
    <p>The Consensus</p><p>US CPI for April (Wed 1230 GMT; Wed 0830 EDT)</p>
    <p>Consensus Forecast, Month over Month: 0.4%</p>
    <p>Consensus Forecast, Year over Year: 5.0%</p>
    <p>US CPI Core, Less Food &amp; Energy</p>
    <p>Consensus Forecast, Year over Year: 5.5%</p>
    <p>Chinese CPI for April (Thu 0130 GMT; Thu 0930 CST)</p>
    <p>Consensus Forecast, Year over Year: 88.0%</p>
    <p>Consensus Data Sources: Econoday Consensus Survey</p></html>'''


def test_real_source_has_two_distinct_future_values_but_no_invented_metadata():
    parsed = parse_weekly_cpi_candidates((ROOT / 'runtime/article.raw.html').read_bytes(), source_url=URL)
    assert parsed['printed_publication_day'] == '2023-05-05'
    assert [v['value'] for v in parsed['candidates']] == [5., 5.5]
    assert {v['series_id'] for v in parsed['candidates']} == {'CPI_YOY', 'CORE_CPI_YOY'}
    assert all(v['seasonal_adjustment'] == 'UNKNOWN' and v['forecast_statistic'] is None for v in parsed['candidates'])
    assert all(v['available_at'] == '2023-05-06T05:00:00+00:00' for v in parsed['candidates'])
    assert not parsed['historical_first_seen_certified']


def test_retrospective_and_foreign_numbers_cannot_enter_us_forecast():
    candidates = parse_weekly_cpi_candidates(example(), source_url=URL)['candidates']
    assert [v['value'] for v in candidates] == [5., 5.5]


@pytest.mark.parametrize('old,new', [(b'May 5, 2023', b'May 11, 2023'),
    (b'Consensus Data Sources: Econoday Consensus Survey', b'No named survey'),
    (b'Looking Ahead:', b'Historical Review:')])
def test_missing_identity_or_postevent_printed_date_reject(old, new):
    with pytest.raises(ValueError):
        parse_weekly_cpi_candidates(example().replace(old, new), source_url=URL)


def test_duplicate_measurements_and_wrong_source_identity_reject():
    duplicated = example().replace(b'<p>Consensus Forecast, Year over Year: 5.0%</p>',
        b'<p>Consensus Forecast, Year over Year: 5.0%</p>' * 2)
    with pytest.raises(ValueError, match='Duplicate'):
        parse_weekly_cpi_candidates(duplicated, source_url=URL)
    with pytest.raises(ValueError, match='identity'):
        parse_weekly_cpi_candidates(example(), source_url=URL.replace('fidelity.econoday.com', 'unverified.example'))


def test_native_admission_cannot_invent_statistic_or_adjustment():
    candidate = parse_weekly_cpi_candidates(example(), source_url=URL)['candidates'][0]
    actual = {key: candidate[key] for key in ['release_id','series_id','reference_period','unit','transformation']}
    actual.update(value=4.9, seasonal_adjustment='NSA', release_stage='initial', version_id='initial',
        source_url='https://www.bls.gov/news.release/archives/cpi_05102023.htm', content_sha256='a'*64,
        published_at='2023-05-10T12:30:00Z', available_at='2023-05-10T13:30:00Z')
    forecasts = pd.DataFrame([candidate], columns=FORECAST_FIELDS)
    with pytest.raises(ValueError, match='Nonempty'):
        admit_macro_surprises(pd.DataFrame([actual]), forecasts, as_of='2023-05-11T00:00:00Z',
                              forecast_source_id='econoday_consensus', forecast_statistic='median')
    # An independently verified provider statistic still cannot fix the missing
    # adjustment basis. The source's numeric 5.0 is not an admitted surprise.
    forecasts['forecast_statistic'] = 'median'
    result = admit_macro_surprises(pd.DataFrame([actual]), forecasts, as_of='2023-05-11T00:00:00Z',
                                  forecast_source_id='econoday_consensus', forecast_statistic='median')
    assert result.status.tolist() == ['unknown_measurement_mismatch:seasonal_adjustment']
    assert not result.surprise_known.any() and result.surprise.isna().all()
