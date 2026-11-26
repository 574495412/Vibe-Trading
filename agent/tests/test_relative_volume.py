"""Verify the 50-session volume ranking and incomplete-window semantics."""
import numpy as np
import pandas as pd

from src.factors.registry import Registry


def test_volume_rank_average_ties_and_past_only():
    index=pd.bdate_range('2023-01-02',periods=150)
    prior=np.arange(1.,151.)
    prior[48:50]=48
    volume=pd.DataFrame({'A':prior,'B':20.},index=index)
    registry=Registry()
    factor='core_equity_relative_volume_50'
    score=registry.compute(factor,{'volume':volume})
    assert score.iloc[:49].isna().all().all()
    assert score.iloc[49]['A']==49/50
    assert score.iloc[49]['B']==25.5/50
    changed=volume.copy()
    changed.iloc[50:]*=3
    other=registry.compute(factor,{'volume':changed})
    pd.testing.assert_frame_equal(score.iloc[:50],other.iloc[:50],check_exact=True)


def test_volume_zero_and_missing_keep_window_unknown():
    index=pd.bdate_range('2023-01-02',periods=180)
    volume=pd.DataFrame({'A':20.,'B':100.},index=index)
    volume.iloc[63,0]=0.
    volume.iloc[72,1]=np.nan
    score=Registry().compute('core_equity_relative_volume_50',{'volume':volume})
    assert score.A.iloc[63:113].isna().all()
    assert score.B.iloc[72:122].isna().all()
    assert score.A.iloc[113]==score.B.iloc[122]==25.5/50
