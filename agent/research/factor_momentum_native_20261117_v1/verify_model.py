"""Independent mature calendar weights and scalar native-combination algebra."""
from decimal import Decimal
from calendar import monthrange
import math
import numpy as np
import pandas as pd
from common import HERE,read,save,panel


def main():
    p=read(HERE/'protocol.json');out=HERE/'runtime'
    base=panel(p['inputs']['baseline42']['path']);axes=panel(p['inputs']['baseline68']['path'])
    original=panel(out/'diagnostic_spreads.csv');independent=panel(out/'independent_diagnostic_spreads.csv')
    endpoints=pd.to_datetime(pd.read_csv(out/'economic_endpoints.csv',index_col=0).iloc[:,0],utc=True)
    endpoints.index=original.index
    maturity=pd.to_datetime(pd.read_csv(out/'maturity.csv',index_col=0).iloc[:,0],utc=True);maturity.index=original.index
    decisions=pd.to_datetime(pd.read_csv(out/'decision_clocks.csv',index_col=0).iloc[:,0],utc=True);decisions.index=base.index
    weights=panel(out/'weights.csv');raw=panel(out/'raw.csv');static=panel(out/'static_equal154.csv')
    assert endpoints.index.equals(original.index)and independent.columns.equals(weights.columns)
    assert (maturity-endpoints).eq(pd.Timedelta(hours=1)).all()
    proof=[];minimum_mean=math.inf
    for day,clock in decisions.items():
        period=day.to_period('M');required=[period-i for i in range(12,0,-1)]
        slots=[]
        for month in required:
            selected=[date for date,end in endpoints.items()if end.tz_convert(None).to_period('M')==month]
            assert len(selected)==1
            label=selected[0];assert maturity.at[label]<=clock and endpoints.at[label]<clock
            slots.append(label)
        expected=[]
        for feature in weights.columns:
            values=independent.loc[slots,feature]
            assert values.notna().all()
            mean=math.fsum(float(x)for x in values)/12
            if mean!=0:minimum_mean=min(minimum_mean,abs(mean))
            expected.append(1 if mean>0 else -1 if mean<0 else 0)
        scale=sum(abs(x)for x in expected);expected=np.array(expected,dtype=float)/scale
        assert np.array_equal(weights.loc[day].to_numpy(),expected)
        proof.append(dict(decision=str(day.date()),oldest_end_month=str(required[0]),latest_end_month=str(required[-1]),
            maximum_source_maturity=max(maturity.loc[slots]).isoformat(),positive_factors=int((expected>0).sum()),negative_factors=int((expected<0).sum())))
    with np.load(p['inputs']['features']['path'])as archive:
        features={name:pd.DataFrame(archive[name],index=axes.index,columns=axes.columns).reindex(base.index)for name in weights.columns}
    actual_cells=0;max_dynamic=max_static=0.;degenerate=0;standardized={}
    for name,frame in features.items():
        z=frame*np.nan
        for day in base.index:
            values=[float(x)for x in frame.loc[day]if pd.notna(x)]
            unit=max(abs(x)for x in values)if values else 1.
            if not unit:unit=1.
            bounded=[x/unit for x in values];mean=math.fsum(bounded)/len(bounded)
            std=math.sqrt(math.fsum((x-mean)**2 for x in bounded)/(len(bounded)-1))
            if std<=1e-12:degenerate+=1;continue
            for symbol in frame.columns:
                value=frame.at[day,symbol]
                if pd.notna(value):z.at[day,symbol]=(float(value)/unit-mean)/std
        standardized[name]=z
    for day in base.index:
        w=weights.loc[day]
        for symbol in base.columns:
            complete=all(pd.notna(features[name].at[day,symbol])for name in weights.columns)and pd.notna(base.at[day,symbol])
            selected=[name for name in weights.columns if pd.notna(standardized[name].at[day,symbol])]
            assert pd.notna(raw.at[day,symbol])==complete
            if not complete:continue
            expected=math.fsum(float(w[name])*standardized[name].at[day,symbol]for name in selected)/math.fsum(abs(float(w[name]))for name in selected)
            equal=math.fsum(standardized[name].at[day,symbol]for name in selected)/len(selected)
            error=abs(raw.at[day,symbol]-expected);static_error=abs(static.at[day,symbol]-equal)
            assert error<1e-10 and static_error<1e-10
            max_dynamic=max(max_dynamic,error);max_static=max(max_static,static_error);actual_cells+=1
    assert actual_cells==20346 and len(proof)==42
    save(HERE/'independent_model_verification.json',dict(weight_decisions=42,weight_cells=weights.size,
        component_spreads_from_independent_scalar_groups=True,minimum_nonzero_absolute_12month_mean=minimum_mean,
        scalar_dynamic_cells=actual_cells,scalar_static_cells=actual_cells,maximum_dynamic_error=max_dynamic,
        maximum_static_error=max_static,standardizer_degenerate_feature_dates=degenerate,
        economic_end_month_separate_from_maturity=True,current_or_future_month_payoffs_used=False,
        native_combiner_or_weight_function_called_by_verifier=False,proofs=proof,goal_complete=False))
    print('MODEL_INDEPENDENTLY_VERIFIED',weights.size,actual_cells,max_dynamic,max_static,flush=True)


if __name__=='__main__':main()
