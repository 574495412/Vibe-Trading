"""All declared cached peer panels, without selecting or refitting features."""
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE,read,save,sha,panel


def main():
    out=HERE/'runtime';raw=panel(out/'raw.csv')
    prior=HERE.parent/'rd_capital_source_native_20261117_v1/runtime_v2/deduplication.json'
    catalog=read(prior);names={r['peer']for kind in ['compared','skipped']for r in catalog[kind]}
    names.add(str(HERE.parent/'rd_capital_source_native_20261117_v1/runtime_v2/raw.csv'))
    names.add(str(HERE.parent/'gross_profitability_source_native_20261117_v1/runtime/raw.csv'))
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes=panel(bundle.parent/'baseline.csv');hashes={str(prior):sha(prior),str(bundle):sha(bundle),str(bundle.parent/'baseline.csv'):sha(bundle.parent/'baseline.csv')}
    compared=[];skipped=[]
    with np.load(bundle)as archive:
        for name in sorted(names):
            if name.startswith('cached_Alpha158_model_input:'):
                frame=pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():hashes[name]=sha(name);frame=panel(name)
            else:skipped.append(dict(peer=name,reason='absent'));continue
            if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
            frame=frame.reindex_like(raw);shared=(frame.notna()&raw.notna()).sum(axis=1)
            values=frame.corrwith(raw,axis=1).where(shared>=30).dropna()
            if len(values)<20:skipped.append(dict(peer=name,reason='fewer20dates30stocks'));continue
            compared.append(dict(peer=name,dates=len(values),mean_abs_pearson=float(values.abs().mean())))
    compared.sort(key=lambda x:-x['mean_abs_pearson']);duplicate=any(x['mean_abs_pearson']>.99 for x in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,
        scope='All declared existing cached peers,notentireRegistry;no afterresultfeatureorweightselection',peer_set_from=str(prior)))
    save(out/'peer_dependencies.json',hashes)
    print('DEDUP',len(compared),len(skipped),compared[:1],flush=True)


if __name__=='__main__':main()
