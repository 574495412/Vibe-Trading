import importlib.util
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.vcp_inputs import vcp_pattern,vcp_composite_order


def reference():
    root=Path(__file__).resolve().parents[1]/'research/vcp_source_native_20261113_v1'
    spec=importlib.util.spec_from_file_location('vcp_source_reference',root/'source_reference.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module,module.reference_namespace(root/'references/source')


def test_native_pattern_matches_pinned_source_on_positive_and_random_cases():
    _,ns=reference();rng=np.random.default_rng(71)
    cases=[]
    close=np.interp(np.arange(130),[0,20,40,60,80,95,105,115,129],[90,100,80,98,90,97,92,97,94])
    volume=np.full(130,100.);volume[15]=400.;volume[-10:]=40.
    cases.append((close,volume))
    for _ in range(20):cases.append((100*np.exp(np.cumsum(rng.normal(0,.008,130))),rng.uniform(50,200,130)))
    positives=0
    for close,volume in cases:
        high,low=close+.1,close-.1
        frame=pd.DataFrame({'High':high,'Low':low,'Close':close,'Volume':volume},index=pd.bdate_range('2020-01-01',periods=130))
        source=ns['analyse_vcp'](frame);actual=vcp_pattern(high,low,close,volume)
        assert source.is_vcp==actual['valid'];positives+=actual['valid']
        for a,b in [(source.pivot,actual['pivot']),(source.stop,actual['stop']),
                    (source.final_range_pct,actual['tightness']),(source.recent_vol_ratio,actual['dryness'])]:
            assert (np.isnan(a) and np.isnan(b)) or a==pytest.approx(b,abs=1e-12)
        assert source.accumulation_signals==actual['accumulations']
    assert positives>=1


def test_split_scale_invariance_and_unknown_window_rejection():
    rng=np.random.default_rng(72);c=100*np.exp(np.cumsum(rng.normal(0,.01,130)));v=rng.uniform(50,150,130)
    a=vcp_pattern(c+.1,c-.1,c,v);b=vcp_pattern((c+.1)/10,(c-.1)/10,c/10,v*10)
    assert a['valid']==b['valid'] and a['dryness']==pytest.approx(b['dryness'])
    with pytest.raises(ValueError):vcp_pattern(c[:-1],c[:-1],c[:-1],v[:-1])
    c[0]=np.nan
    with pytest.raises(ValueError):vcp_pattern(c,c,c,v)


def test_rank_sum_is_source_composite_not_one_metric():
    _,ns=reference()
    values=[dict(symbol='A',rs=.8,tightness=.1,dryness=.8),dict(symbol='B',rs=.7,tightness=.02,dryness=.4),
            dict(symbol='C',rs=.6,tightness=.05,dryness=.5)]
    expected=[dict(t=x['symbol'],rs=x['rs'],tight=x['tightness'],dry=x['dryness']) for x in values]
    ns['_rank_triggered'](expected,ns['CONFIG'].backtest)
    assert [x['symbol'] for x in vcp_composite_order(values)]==[x['t'] for x in expected]


def test_source_intrabar_entry_depends_on_final_volume_and_closing_regime():
    module,ns=reference()
    high=module.clock_witness(ns,volume=1000.)
    low=module.clock_witness(ns,volume=100.)
    down=module.clock_witness(ns,volume=1000.,market_close=80.)
    assert len(high)==1 and not low and not down
    assert high[0]['entry']==110.


def test_source_ignores_entry_bar_stop_crossing():
    module,ns=reference();trades=module.clock_witness(ns,entry_low=85.)
    assert len(trades)==1 and trades[0]['stop']==90. and trades[0]['exit_reason']=='open_end'
