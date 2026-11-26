from pathlib import Path
import zipfile

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.alfred_sahm_realtime import load_sahm_vintage_archive, monthly_sahm_states


VINTAGES = ['2023-03-30', '2023-04-27']


def archive(tmp_path, *, series='SAHMREALTIME', units='Percentage Points', frequency='Monthly',
            adjustment='Seasonally Adjusted', values=None, extra=False):
    readme = (f'Series ID: {series}\nOutput Format: Observations by Vintage Date, All Observations\n'
              f'Units\n{units} 2019-09-06 Current\nFrequency\n{frequency} 2019-09-06 Current\n'
              f'Seasonal Adjustment\n{adjustment} 2019-09-06 Current\n'
              'Vintage Dates Specified:\n' + '\n'.join(VINTAGES) + '\n')
    values = values if values is not None else ['2023-01-01,-0.03,-0.03', '2023-02-01,0.50,0.49', '2023-03-01,.,0.00']
    path = tmp_path/'source.zip'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('README.txt', readme)
        z.writestr('vintages_starting_2023-03-30.csv',
            'observation_date,SAHMREALTIME_20230330,SAHMREALTIME_20230427\n'+'\n'.join(values)+'\n')
        if extra:
            z.writestr('extra.txt', 'unexpected')
    return path


def load(path):
    return load_sahm_vintage_archive(path, expected_vintages=VINTAGES,
        observation_start='2023-01-01', observation_end='2023-03-31')


def test_source_vintage_and_published_threshold_are_distinct_from_revisions(tmp_path):
    table = load(archive(tmp_path))
    assert table.loc['2023-01-01', VINTAGES[0]] == -0.03
    assert pd.isna(table.loc['2023-03-01', VINTAGES[0]])
    result = monthly_sahm_states(table, pd.to_datetime(['2023-03-31', '2023-04-28']))
    assert list(result.sahm_value) == [0.5, 0.0]
    assert list(result.risk_high) == [True, False]
    assert list(result.reference_period) == ['2023-02', '2023-03']
    assert pd.Timestamp(result.decision_at.iloc[0]) == pd.Timestamp('2023-03-31T20:00:00Z')
    assert pd.Timestamp(result.available_at.iloc[0]) == pd.Timestamp('2023-03-31T06:00:00Z')
    later_revision = table.copy()
    later_revision.loc['2023-02-01', VINTAGES[1]] = 999
    pd.testing.assert_series_equal(result.iloc[0], monthly_sahm_states(later_revision, pd.to_datetime(['2023-03-31'])).iloc[0])


@pytest.mark.parametrize('kw', [dict(series='SAHMCURRENT'), dict(units='Index'), dict(frequency='Daily, 7-Day'),
    dict(adjustment='Not Seasonally Adjusted'), dict(extra=True)])
def test_original_series_metadata_and_archive_contract(tmp_path, kw):
    with pytest.raises(ValueError):
        load(archive(tmp_path, **kw))


@pytest.mark.parametrize('values', [
    ['2023-01-01,-0.03,-0.03', '2023-03-01,.,0.00'],
    ['2023-02-01,0.50,0.49', '2023-03-01,.,0.00'],
    ['2023-01-01,-0.03,-0.03', '2023-02-01,0.5,0.49', '2023-03-01,.,0.00', '2023-04-01,.,0.00'],
    ['2023-01-01,-0.03,-0.03', '2023-02-01,0.5,0.49', '2023-04-01,0.00,0.00'],
    ['2023-01-01,-0.03,-0.03', '2023-02-01,Infinity,0.49', '2023-03-01,.,0.00'],
    ['2023-01-01,-0.03,-0.03', '2023-02-01,NA,0.49', '2023-03-01,.,0.00'],
])
def test_bad_grids_values_and_future_observations_rejected(tmp_path, values):
    with pytest.raises(ValueError):
        load(archive(tmp_path, values=values))


def test_missing_latest_reference_never_uses_older_value(tmp_path):
    table = load(archive(tmp_path))
    table.loc['2023-02-01', VINTAGES[0]] = np.nan
    result = monthly_sahm_states(table, pd.to_datetime(['2023-03-31']))
    assert not result.state_known.iloc[0] and pd.isna(result.sahm_value.iloc[0])
    assert pd.isna(result.risk_high.iloc[0])
    missing = monthly_sahm_states(table.drop(columns=VINTAGES[0]), pd.to_datetime(['2023-03-31']))
    assert not missing.state_known.iloc[0]


@pytest.mark.parametrize('value,alarm', [(0.49,False),(0.50,True),(0.51,True),(-0.03,False),(0.,False)])
def test_exact_published_alarm_boundary(tmp_path, value, alarm):
    table = load(archive(tmp_path));table.loc['2023-02-01', VINTAGES[0]] = value
    assert bool(monthly_sahm_states(table,pd.to_datetime(['2023-03-31'])).risk_high.iloc[0]) is alarm


@pytest.mark.parametrize('decisions', [['2023-03-30'], ['2023-03-31','2023-03-31'], ['2023-04-28','2023-03-31']])
def test_exact_ordered_month_end_clocks(tmp_path, decisions):
    with pytest.raises(ValueError):
        monthly_sahm_states(load(archive(tmp_path)),pd.to_datetime(decisions))


def test_real_exchange_early_close(tmp_path):
    table = pd.DataFrame({'2024-11-28':[.5]},index=pd.to_datetime(['2024-10-01']))
    result=monthly_sahm_states(table,pd.to_datetime(['2024-11-29']))
    assert pd.Timestamp(result.decision_at.iloc[0]) == pd.Timestamp('2024-11-29T18:00:00Z')


def test_injected_boolean_is_not_a_published_numeric_point():
    table=pd.DataFrame({'2023-03-30':[True]},index=pd.to_datetime(['2023-02-01']))
    with pytest.raises(ValueError,match='Boolean'):
        monthly_sahm_states(table,pd.to_datetime(['2023-03-31']))


def test_known_prefix_schema_does_not_depend_on_future_unknowns(tmp_path):
    table=load(archive(tmp_path));table.loc['2023-03-01',VINTAGES[1]]=np.nan
    both=monthly_sahm_states(table,pd.to_datetime(['2023-03-31','2023-04-28']))
    prefix=monthly_sahm_states(table,pd.to_datetime(['2023-03-31']))
    pd.testing.assert_frame_equal(both.iloc[:1],prefix,check_exact=True)
