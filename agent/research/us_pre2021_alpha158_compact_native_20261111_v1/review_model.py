"""Review fitted-month diagnostics and the actual-held terminal failure only."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import pandas as pd
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,STUDIES,read,save,sha


def main():
    records=read(HERE/'runtime/model/training_records.json')
    fitted=[x for x in records if x['mode']=='ridge'];weights=pd.DataFrame([x['coefficients'] for x in fitted],index=[x['decision'] for x in fitted])
    normalized=weights.div(weights.abs().sum(axis=1),axis=0)
    normalized.to_csv(HERE/'runtime/model/normalized_weights_review.csv')
    save(HERE/'model_weight_review.json',dict(fitted_months=len(fitted),fallback_months=len(records)-len(fitted),
        first_fitted_decision=fitted[0]['decision'],last_fitted_decision=fitted[-1]['decision'],
        negative_weight_months={c:int(weights[c].lt(0).sum()) for c in weights},
        median_abs_normalized_weight={c:float(normalized[c].abs().median()) for c in normalized},
        last_coefficients=fitted[-1]['coefficients'],qualification='A missing indicator is a disclosed model design feature, not independently established economic alpha; signed coefficients were learned solely from past completed labels.'))
    # The inherited calendar split omits a boundary month; show all12 fitted
    # early months explicitly, without replacing the original all-period gate.
    out=HERE/'runtime/inputs_early';days=pd.DatetimeIndex([x['decision'] for x in fitted if x['decision']<='2022-11-30'])
    assert len(days)==12
    labels=pd.read_csv(out/'diagnostics/all/returns.csv',index_col=0,parse_dates=True).reindex(days)
    dest=out/'supporting_fitted_months';dest.mkdir(exist_ok=False);labels.to_csv(dest/'returns.csv')
    receipts=[]
    for policy in ['full','learned']:
        frame=pd.read_csv(out/(policy+'.csv'),index_col=0,parse_dates=True).reindex(days).where(labels.notna())
        frame.to_csv(dest/(policy+'.csv'))
        result=json.loads(FactorAnalysisTool().execute(factor_csv=str(dest/(policy+'.csv')),return_csv=str(dest/'returns.csv'),output_dir=str(dest/'artifacts'/policy),n_groups=5))
        assert result['status']=='ok',result
        receipts.append(dict(cohort='early',split='supporting_fitted_months',factor=policy,result=result,factor_csv=str(dest/(policy+'.csv')),return_csv=str(dest/'returns.csv')))
    save(HERE/'supporting_model_factor_receipts.json',receipts)
    print('REVIEWED57 causal fits;2 supporting fitted-month native diagnostics;original gates unchanged')


if __name__=='__main__':main()
