"""Source and clock admission tests; synthetic values are not profit evidence."""
import hashlib

import pandas as pd
import pytest

from backtest.loaders.mufg_weekly_cpi import parse_mufg_weekly_cpi
from backtest.loaders.macro_surprises import (
    FORECAST_FIELDS, RELEASE_FIELDS, admit_macro_surprises, monthly_macro_surprise_states,
)

URL='https://www.mufgresearch.com/fx/fx-weekly-10-may-2024/'


def html(row=None, extra='', revision=''):
    row=row or '<tr><td>USD</td><td>05/15/2024</td><td>13:30</td><td>CPI YoY</td><td>Apr</td><td>3.4%</td><td>3.5%</td><td>!!!</td></tr>'
    return ('<html><head>'+revision+'</head><body><h1>FX Weekly</h1>'
        '<div class="publication-header__details"><ul><li>By Example Author</li>'
        '<li>May 10, 2024</li></ul></div>'
        '<table><tr><td>Ccy</td><td>Date</td><td>BST</td><td>Indicator/Event</td>'
        '<td>Period</td><td>Consensus</td><td>Previous</td><td>Mkt Moving</td></tr>'
        +row+extra+'</table><p>Source: Bloomberg, Macrobond &amp; MUFG GMR</p></body></html>').encode()


def parse(body=None, **changes):
    body=html()if body is None else body
    args=dict(source_url=URL,content_sha256=hashlib.sha256(body).hexdigest(),
        reference_period='2024-04',release_at='2024-05-15T12:30:00Z')
    args.update(changes)
    return parse_mufg_weekly_cpi(body,**args)


def test_exact_forecast_identity_units_and_conservative_clocks():
    result=parse();f=result['forecast']
    assert result['status']=='known_calendar_forecast'
    assert f['value']==3.4 and f['seasonal_adjustment']=='NSA'and f['transformation']=='YoY'
    assert f['published_at']=='2024-05-10T23:00:00+00:00'
    assert f['available_at']=='2024-05-11T00:00:00+00:00'
    assert f['forecast_statistic']=='consensus_unspecified'
    assert not result['original_historical_bytes_certified']and not result['canonical_present']
    assert result['calendar_source_caption']=='Source: Bloomberg, Macrobond & MUFG GMR'


@pytest.mark.parametrize('change',[
    {'source_url':URL.replace('fx-weekly','template-sample-fx-weekly')},
    {'source_url':URL.replace('www.mufgresearch.com','example.org')},
    {'source_url':URL+'?updated=1'},
    {'content_sha256':'a'*64},
    {'release_at':'2024-05-15'},
    {'latency_hours':True},
])
def test_source_identity_hash_and_explicit_clock_requirements(change):
    with pytest.raises(ValueError):parse(**change)


@pytest.mark.parametrize('old,new',[
    (b'May 10, 2024',b'May 11, 2024'),(b'<h1>FX Weekly',b'<h1>FX Daily'),
    (b'<td>Consensus</td>',b'<td>Actual</td>'),
    (b'Source: Bloomberg, Macrobond &amp; MUFG GMR',b'Unknown data'),
    (b'<td>BST</td>',b'<td>GMT</td>'),
])
def test_heading_date_statistic_caption_and_source_season_fail_closed(old,new):
    with pytest.raises(ValueError):parse(html().replace(old,new))


def test_explicit_postrelease_revision_never_uses_original_byline():
    result=parse(html(revision='<meta property="article:modified_time" content="2024-05-16">'))
    assert result['forecast']is None
    assert result['status']=='unknown_source_not_available_before_release'
    result=parse(html(revision='<meta property="article:modified_time" content="2024-05-14T10:00:00+01:00">'))
    assert result['forecast']['published_at']=='2024-05-14T09:00:00+00:00'


@pytest.mark.parametrize('old,new',[(b'3.4%',b'--'),(b'<td>Apr</td>',b'<td>May</td>'),
    (b'CPI YoY',b'Core CPI YoY'),(b'<td>USD</td>',b'<td>EUR</td>'),
    (b'13:30',b'12:30')])
def test_missing_or_wrong_reference_event_clock_and_previous_value_not_used(old,new):
    result=parse(html().replace(old,new))
    assert result['forecast']is None and result['status'].startswith('unknown_')


def test_complete_table_date_orientation_and_duplicate_rows():
    result=parse(html().replace(b'05/15/2024',b'15/05/2024'))
    assert result['forecast']['value']==3.4
    # Neither interpretation is within the declared weekly calendar.
    with pytest.raises(ValueError):parse(html().replace(b'05/15/2024',b'06/15/2024'))
    soup_row='<tr><td>USD</td><td>05/15/2024</td><td>13:30</td><td>CPI YoY</td><td>Apr</td><td>9.9%</td><td>3.5%</td><td>!!!</td></tr>'
    assert parse(html(extra=soup_row))['status']=='unknown_missing_or_duplicate_matching_headline_calendar_row'


def contracts():
    forecast=parse()['forecast']
    actual={k:forecast[k]for k in RELEASE_FIELDS if k not in {'release_stage','value'}}
    actual.update(value=3.5,release_stage='initial',version_id='original',
        published_at='2024-05-15T12:30:00Z',available_at='2024-05-15T13:30:00Z',
        source_url='https://example.org/bls',content_sha256='b'*64)
    return pd.DataFrame([actual],columns=RELEASE_FIELDS),pd.DataFrame([forecast],columns=FORECAST_FIELDS)


def test_native_unspecified_consensus_requires_explicit_optin_preserves_label():
    a,f=contracts();args=dict(as_of='2024-05-31T20:00Z',forecast_source_id='MUFG_weekly_calendar',
        forecast_statistic='consensus_unspecified')
    with pytest.raises(ValueError):admit_macro_surprises(a,f,**args)
    result=admit_macro_surprises(a,f,**args,allow_unspecified_consensus=True).iloc[0]
    assert result.surprise==pytest.approx(.1)and result.surprise_known
    assert result.forecast_statistic=='consensus_unspecified'
    # Explicit mean/median cannot match unspecified even in opt-in mode.
    other=admit_macro_surprises(a,f,**{**args,'forecast_statistic':'median'},allow_unspecified_consensus=True).iloc[0]
    assert not other.surprise_known
    for bad in [1,None,'yes']:
        with pytest.raises(ValueError):admit_macro_surprises(a,f,**args,allow_unspecified_consensus=bad)


def test_monthly_native_unspecified_consensus_latest_missing_and_future_invariance():
    a,f=contracts();args=dict(series_id='CPI_YOY',forecast_source_id='MUFG_weekly_calendar',
        forecast_statistic='consensus_unspecified',allow_unspecified_consensus=True)
    decisions=pd.to_datetime(['2024-05-31','2024-06-28'])
    states=monthly_macro_surprise_states(a,f,decisions,**args)
    assert states.iloc[0].state_known and states.iloc[0].risk_high
    assert not states.iloc[1].state_known
    later=a.iloc[0].to_dict();later.update(reference_period='2024-05',release_id='CPI_YOY:2024-05',value=-999,
        published_at='2024-06-12T12:30Z',available_at='2024-06-12T13:30Z')
    extra=pd.concat([a,pd.DataFrame([later])],ignore_index=True)
    changed=monthly_macro_surprise_states(extra,f,decisions,**args)
    assert changed.iloc[1].status=='unknown_no_pre_release_forecast'
    pd.testing.assert_frame_equal(states.iloc[:1],changed.iloc[:1])
