import pandas as pd
import pytest
from src.factors.registry import Registry,RegistryError,SkipAlpha,AlphaMeta

def make_registry(tmp_path,nullable):
    root=tmp_path/'zoo';core=root/'core';core.mkdir(parents=True)
    meta=dict(id='demo_financial_fallback',theme=['quality'],formula_latex='a+fallback(b)',columns_required=['fund:a','fund:b'],nullable_columns=nullable,universe=['equity_us'],frequency=['1d'],decay_horizon=1,min_warmup_bars=0,stage='research')
    (core/'fallback.py').write_text('__alpha_meta__='+repr(meta)+'\ndef compute(panel):\n return panel["fund:a"].fillna(999.)+panel["fund:b"].fillna(0.)\n')
    return Registry(zoo_root=root)

def frames():
    return {'fund:a':pd.DataFrame({'A':[2.,3.]}),'fund:b':pd.DataFrame({'A':[4.,float('nan')]})}

def test_nullable_explicit_fallback_preserves_raw_missing(tmp_path):
    r=make_registry(tmp_path,['fund:b']);x=frames();out=r.compute('demo_financial_fallback',x)
    assert out.A.tolist()==[6.,3.]and pd.isna(x['fund:b'].iloc[1,0])

def test_default_nan_contract_unchanged(tmp_path):
    r=make_registry(tmp_path,[]);out=r.compute('demo_financial_fallback',frames())
    assert out.iloc[0,0]==6 and pd.isna(out.iloc[1,0])

def test_nullable_still_requires_column_presence(tmp_path):
    r=make_registry(tmp_path,['fund:b']);x=frames();del x['fund:b']
    with pytest.raises(SkipAlpha):r.compute('demo_financial_fallback',x)

def test_nullable_still_requires_identical_axes(tmp_path):
    r=make_registry(tmp_path,['fund:b']);x=frames();x['fund:b'].columns=['OTHER']
    with pytest.raises(RegistryError,match='identical'):r.compute('demo_financial_fallback',x)

def test_nonnullable_cannot_fabricate_input(tmp_path):
    r=make_registry(tmp_path,['fund:b']);x=frames();x['fund:a'].iloc[1,0]=float('nan')
    out=r.compute('demo_financial_fallback',x);assert pd.isna(out.iloc[1,0])

@pytest.mark.parametrize('nullable',[['close'],['fund:undeclared'],['fund:b','fund:b'],['sector']])
def test_bad_nullable_contract_rejected(tmp_path,nullable):
    r=make_registry(tmp_path,nullable);assert r.health()['failed']==1
