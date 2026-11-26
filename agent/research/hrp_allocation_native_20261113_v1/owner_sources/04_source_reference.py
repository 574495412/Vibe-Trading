"""Pinned MIT source static-method audit; never a primary portfolio/account."""
import ast
import numpy as np
import pandas as pd
import scipy.cluster.hierarchy as sch
from common import HERE,read,sha


def source_weights(returns):
    path=HERE/'references/hierarchical_portfolio.py'
    receipt=next(r for r in read(HERE/'source_receipts.json')if r['path']==str(path))
    assert sha(path)==receipt['sha256']
    tree=ast.parse(path.read_text());original=next(n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=='HRPOpt')
    methods=[n for n in original.body if isinstance(n,ast.FunctionDef)and n.name in {'_get_cluster_var','_get_quasi_diag','_raw_hrp_allocation'}]
    assert len(methods)==3
    cls=ast.ClassDef(name='HRPOpt',bases=[],keywords=[],body=methods,decorator_list=[])
    module=ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[]))
    namespace={'np':np,'pd':pd,'sch':sch}
    exec(compile(module,str(path),'exec'),namespace)
    ref=namespace['HRPOpt'];cov=returns.cov();corr=returns.corr()
    from scipy.spatial.distance import squareform
    distance=np.sqrt(np.clip((1.-corr)/2.,a_min=0.,a_max=1.))
    link=sch.linkage(squareform(distance,checks=False),'single')
    ordered=list(corr.index[ref._get_quasi_diag(link)])
    return ref._raw_hrp_allocation(cov,ordered).reindex(returns.columns)


def independent_window(price,events,names,decision):
    """Scalar source-input reconciliation;never creates funded returns."""
    frame=price.loc[:pd.Timestamp(decision),sorted(names)].tail(253)
    assert len(frame)==253
    records=[];dates=[]
    for i in range(1,len(frame)):
        day=frame.index[i];values=[]
        for symbol in frame:
            a=float(frame.iloc[i-1][symbol]);b=float(frame.iloc[i][symbol])
            if not np.isfinite(a)or not np.isfinite(b)or a<=0 or b<=0 or bool(events.at[day,symbol]):break
            values.append(b/a-1.)
        if len(values)==len(frame.columns):records.append(values);dates.append(day)
    assert len(records)>=126
    return pd.DataFrame(records,index=pd.DatetimeIndex(dates),columns=frame.columns)
