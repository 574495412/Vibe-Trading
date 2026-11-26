"""Reconcile the rejected raw inference corpus;no labels or account simulation."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.chart_image_inputs import render_chart_20

HERE=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    protocol=read(HERE/'validation_protocol.json')
    for path,digest in protocol['source_dependencies'].items():assert sha(path)==digest,path
    root=HERE/'runtime/inputs';manifest=read(root/'image_manifest.json');inference=read(root/'inference_receipt.json')
    assert sha(root/'images.npy')==manifest['images_sha256']
    assert inference['status']=='complete' and sha(root/'probabilities.npy')==inference['probabilities_sha256']
    images=np.load(root/'images.npy',mmap_mode='r',allow_pickle=False)
    probabilities=np.load(root/'probabilities.npy',allow_pickle=False)
    parent=read(protocol['parent_prepared'])['markets']['US']
    for path,digest in parent['input_hashes'].items():assert sha(path)==digest,path
    sources={x['symbol']:x for x in yaml.safe_load(Path(parent['bridge']).read_text())['sources']}
    dates=pd.DatetimeIndex(parent['calendars']['monthly']['decisions'])
    codes=pd.read_csv(protocol['price_label_path'],nrows=0,index_col=0).columns.tolist()
    mask=pd.read_csv(protocol['nonordinary_path'],index_col=0,parse_dates=True)
    calendar=xcals.get_calendar('XNYS',start=mask.index[0],end=mask.index[-1])
    spans={d:calendar.sessions[calendar.sessions<=d][-39:] for d in dates}
    snapshots=[];values=defaultdict(list);reasons=Counter();number=0
    for symbol in codes:
        quote=pd.read_csv(sources[symbol]['path'],usecols=['date','open','high','low','close','volume'],
                          parse_dates=['date'],float_precision='round_trip').set_index('date')
        for day in dates:
            span=spans[day];out=render_chart_20(quote.reindex(span),span,mask[symbol].reindex(span));score=None
            if out['image'] is not None:
                assert np.array_equal(out['image'],images[number]),(symbol,str(day))
                score=float(probabilities[number,1]);values[str(day.date())].append(score);number+=1
            else:reasons[out['reason']]+=1
            snapshots.append(dict(symbol=symbol,decision=str(day.date()),score=score,reason=out['reason']))
    assert number==len(images)==len(probabilities)==19460 and len(snapshots)==20790
    support=[]
    gate=protocol['input_support_gate']['minimum_varied_finite_stocks_each_decision']
    for day in dates:
        a=np.array(values[str(day.date())]);unique=np.unique(a)
        support.append(dict(decision=str(day.date()),finite_stocks=len(a),distinct_probabilities=len(unique),
            minimum=float(a.min()) if len(a) else None,maximum=float(a.max()) if len(a) else None,standard_deviation=float(a.std()) if len(a) else None,
            input_gate_passes=len(a)>=gate and len(unique)>1))
    failed=[x for x in support if not x['input_gate_passes']]
    assert failed,'This diagnostic must not release the original failed gate'
    (root/'rejected_snapshots.json').write_text(json.dumps(snapshots,indent=2,allow_nan=False)+'\n')
    result=dict(status='rejected_frozen_input_support_gate',completed_at=datetime.now(timezone.utc).isoformat(),
        actual_source_windows=20790,known_images=number,unknown_windows=20790-number,
        source_unknown_reasons=dict(reasons),all19460_native_images_rebuilt_exact=True,
        model_identity=inference['model_identity'],decision_support=support,failed_decisions=failed,
        failure_scope='Full fixed input gate fails for missing or constant crosssections;not a funded return rejection or allCNNclaim',
        no_parameter_pixel_weight_or_threshold_change=True,native_factor_analysis_calls=0,
        native_accounts=0,sqlite_initial_benches=0,new_registry_definitions=1,
        root_inference_engineering_tests=9,core_registry_tests=9,
        goal_complete=False,production_eligible=False,return_evidence='NOT_RUN',
        dependencies={str(q):sha(q) for q in [HERE/'validation_protocol.json',HERE/'build_inputs.py',
            HERE/'infer_images.py',Path(__file__),root/'images.npy',root/'image_manifest.json',
            root/'probabilities.npy',root/'inference_receipt.json',
            HERE.parents[2]/'agent/backtest/loaders/chart_image_inputs.py',
            HERE.parents[2]/'agent/src/quantlib/frozen_chart_model.py',
            HERE.parents[2]/'agent/src/factors/zoo/core/chart_up_probability_20.py']})
    (HERE/'results.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('FROZEN_CHART_INPUT_REJECTION',len(failed),'constant/unsupported decisions;',number,'exact rebuilt images;NO financial results',flush=True)


if __name__=='__main__':main()
