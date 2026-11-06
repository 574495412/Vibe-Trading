"""PIT raw-score ranking parity through the native factor registry."""
import numpy as np
import pandas as pd
from src.factors.registry import Registry


def test_common_eligibility_sector_minimum_and_ties():
    columns=[str(i) for i in range(22)]
    eq=pd.DataFrame([list(range(22))],index=pd.to_datetime(['2024-01-31']),columns=columns,dtype=float)
    eq.iloc[0,1]=eq.iloc[0,0]
    momentum=-eq.copy();momentum.iloc[0,9]=np.nan
    sector=pd.DataFrame([['thin']*10+['large']*12],index=eq.index,columns=columns)
    panel={'fund:earnings_quality':eq,'fund:momentum_12_1':momentum,'sector':sector}
    registry=Registry()
    a=registry.compute('core_earnings_common_rank',panel)
    b=registry.compute('core_momentum_common_rank',panel)
    assert a.iloc[0,:10].isna().all() and b.iloc[0,:10].isna().all()
    assert a.iloc[0,10]==1/13 and b.iloc[0,10]==12/13
    assert a.iloc[0,21]==12/13 and b.iloc[0,21]==1/13
    momentum.iloc[0,9]=-9
    a=registry.compute('core_earnings_common_rank',panel)
    assert a.iloc[0,0]==a.iloc[0,1]==1.5/11
