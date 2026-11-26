import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry
from src.factors.zoo.core.parent_continuing_income_streak import FIELDS,compute

def values(growth):
    income=[0.]*13
    for j in range(8,-1,-1):income[j]=income[j+4]+growth[j]
    return {field:pd.DataFrame({'A':[income[i]]},index=pd.to_datetime(['2023-03-31']))for i,field in enumerate(FIELDS)}

@pytest.mark.parametrize('length',range(1,9))
def test_repository_nonpositive_boundary_branches(length):
    growth=[2.]*9;growth[length]=0.
    result=Registry().compute('core_parent_continuing_income_streak',values(growth))
    assert result.iloc[0,0]==length

def test_source_all_positive_and_current_nonpositive_keep_zero_not_eight():
    assert compute(values([2.]*9)).iloc[0,0]==0
    assert compute(values([0.]+[2.]*8)).iloc[0,0]==0

def test_unknown_history_is_not_zero_or_positive_financial_evidence():
    panel=values([2.,0.]+[2.]*7);panel[FIELDS[-1]].iloc[0,0]=np.nan
    assert np.isnan(compute(panel).iloc[0,0])

def test_negative_income_and_constant_shift_do_not_change_growth_branches():
    panel=values([2.,2.,-1.]+[2.]*6);shift={k:v-100 for k,v in panel.items()}
    assert compute(shift).iloc[0,0]==compute(panel).iloc[0,0]==2

def test_axis_mismatch_rejects_instead_of_aligning_future_inputs():
    panel=values([2.]*9);panel[FIELDS[1]].index=pd.to_datetime(['2023-04-30'])
    with pytest.raises(ValueError):compute(panel)
