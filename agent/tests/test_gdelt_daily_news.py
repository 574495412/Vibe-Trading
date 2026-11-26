import io,zipfile
import pandas as pd
import numpy as np
import pytest
from backtest.loaders.gdelt_daily_news import DAILY_FIELDS,daily_available_at,latest_admitted_daily_day,frozen_name_daily_inputs
from src.factors.registry import Registry
DAY=pd.Timestamp('2023-03-30');URL='https://data.gdeltproject.org/gkg/20230330.gkg.csv.zip'
def aliases():return pd.DataFrame([dict(alias='Acme Inc.',symbol='ACME.US',known_at='2022-01-01T00:00:00Z',source_sha256='a'*64),dict(alias='Other Inc',symbol='OTHER.US',known_at='2022-01-01T00:00:00Z',source_sha256='b'*64)])
def row(org='Acme Inc',tone=2,n=1,url='https://example.com/a'):
    data={k:'' for k in DAILY_FIELDS};data.update(DATE='20230330',NUMARTS=str(n),ORGANIZATIONS=org,TONE=f'{tone},2,0,2,15,0',SOURCES='example.com',SOURCEURLS=url);return '\t'.join(data[k] for k in DAILY_FIELDS)
def archive(rows):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('daily.csv','\t'.join(DAILY_FIELDS)+'\n'+'\n'.join(rows)+'\n')
    return out.getvalue()
def test_single_name_count_and_native_registry_values():
    result=frozen_name_daily_inputs(archive([row(tone=2,n=10),row(tone=-4,url='https://other.example/b')]),DAY,aliases(),source_url=URL)
    f=result['features'];assert f.at['ACME.US','nameset_count']==2 and f.at['ACME.US','nameset_tone_sum']==-2 and f.at['OTHER.US','nameset_count']==0
    panel=dict(close=pd.DataFrame(1,index=[DAY],columns=f.index),daily_nameset_count=pd.DataFrame([f.nameset_count],index=[DAY]),daily_nameset_tone_sum=pd.DataFrame([f.nameset_tone_sum],index=[DAY]))
    r=Registry();assert r.compute('core_neg_daily_name_coverage',panel).at[DAY,'ACME.US']==pytest.approx(-np.log(3))
    assert r.compute('core_daily_name_document_tone',panel).at[DAY,'ACME.US']==pytest.approx(-.01)
    assert r.compute('core_daily_name_document_tone',panel).at[DAY,'OTHER.US']==0

def test_exact_duplicates_merge_multiplicity_does_not_weight_tone():
    r=frozen_name_daily_inputs(archive([row(tone=1,n=20),row(tone=1,n=20),row(tone=3,url='https://other.example/b')]),DAY,aliases(),source_url=URL)
    assert r['features'].at['ACME.US','nameset_count']==2 and r['features'].at['ACME.US','nameset_tone_sum']==4 and r['audit']['duplicate_raw_namesets']==1

def test_multi_issuer_rows_do_not_receive_tone():
    r=frozen_name_daily_inputs(archive([row(org='Acme Inc;Other Inc')]),DAY,aliases(),source_url=URL)
    assert r['features'].nameset_count.eq(0).all() and r['audit']['multi_or_ambiguous_name_namesets']==1

def test_ambiguous_alias_is_unknown_not_zero_news():
    a=aliases();a.loc[1,'alias']='Acme Inc'
    r=frozen_name_daily_inputs(archive([row()]),DAY,a,source_url=URL)
    assert r['features'].isna().all().all()

@pytest.mark.parametrize('change',[dict(known_at='2023-01-01T00:00:00Z'),dict(known_at='2022-01-01'),dict(source_sha256='bad')])
def test_future_naive_or_unsourced_alias_rejects(change):
    a=aliases()
    for key,val in change.items():a.loc[0,key]=val
    with pytest.raises(ValueError):frozen_name_daily_inputs(archive([row()]),DAY,a,source_url=URL)

def test_daily_clock_and_early_close_are_causal():
    assert daily_available_at(DAY)==pd.Timestamp('2023-03-31T12:00:00Z')
    assert latest_admitted_daily_day('2023-03-31T11:59:59Z')==pd.Timestamp('2023-03-29')
    assert latest_admitted_daily_day('2023-03-31T12:00:00Z')==DAY
    assert latest_admitted_daily_day('2024-07-03T17:00:00Z')==pd.Timestamp('2024-07-02')

def test_bad_header_or_date_or_tone_rejects():
    for bad in [archive([row().replace('20230330','20230331')]),archive([row(tone=float('nan'))]),archive([row(n=0)])]:
        with pytest.raises(ValueError):frozen_name_daily_inputs(bad,DAY,aliases(),source_url=URL)

def test_registry_unknown_count_or_impossible_tone_stays_unknown():
    p=dict(close=pd.DataFrame([[1.,1.,1.,1.,1.]]),daily_nameset_count=pd.DataFrame([[np.nan,-1.,1.5,1.,1.]]),daily_nameset_tone_sum=pd.DataFrame([[0.,0.,0.,101.,50.]]))
    result=Registry().compute('core_daily_name_document_tone',p)
    assert result.iloc[:,:4].isna().all().all() and result.iloc[0,4]==.5
