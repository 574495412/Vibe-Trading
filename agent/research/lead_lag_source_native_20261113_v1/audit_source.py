"""Execute only reviewed source pure functions on synthetic inputs."""
import ast
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd

from common import HERE,save,sha
from src.quantlib.lead_lag_clusters import rw_projection


def extract(path,names,namespace):
    source=ast.parse(path.read_text())
    body=[node for node in source.body if isinstance(node,ast.FunctionDef) and node.name in names]
    assert {n.name for n in body}==set(names)
    exec(compile(ast.Module(body=body,type_ignores=[]),str(path),'exec'),namespace)


def main():
    root=HERE/'references/source'
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()=='15b3fb65ddf8c1d143ededc21146d93d131e744f'
    namespace={'np':np,'pd':pd}
    path=root/'code/real_data/strategy_utils.py'
    extract(path,['flow_graph_process','signal_aggregate','weighted_flow_signal'],namespace)
    observed=[]
    class Witness:
        def __init__(self,leading,target):self.leading=leading;self.target=target
        def predict(self,series):
            observed.append(dict(expected_leading=self.leading,target=self.target,actual_input=int(series.name)))
            return float(series.mean())
    cluster_models=pd.DataFrame({target:[Witness(lead,target) for lead in range(3)] for target in range(3)})
    cluster=pd.Series([0,1,2],index=['A','B','C'])
    frame=pd.DataFrame({'A':.002,'B':.02,'C':-.01},index=pd.bdate_range('2020-01-01',periods=5))
    flow=np.array([[0.,.2,.3],[.9,0.,0.],[0.,0.,0.]])
    signal=namespace['weighted_flow_signal'](frame,cluster,flow,1,.9,True,False,cluster_models,4)
    assert len(observed)==9 and sum(x['expected_leading']!=x['actual_input'] for x in observed)==6
    assert abs(signal['A']-.002/3)<1e-15 and abs(signal['A']-.02/3)>.001
    path2=root/'code/models/herm_matrix_algo.py'
    extract(path2,['normalise_adj'],namespace)
    skew=np.array([[0.,2.,1.],[-2.,0.,.4],[-1.,-.4,0.]])
    row=namespace['normalise_adj'](pd.DataFrame(1j*skew),'rw')
    values,vectors=np.linalg.eigh(row)
    original_error=float(np.max(np.abs(row@vectors-vectors*values)))
    _,_,correct_error=rw_projection(skew,2)
    assert original_error>1e-3 and correct_error<1e-12
    save(HERE/'source_implementation_audit.json',dict(
        source_commit='15b3fb65ddf8c1d143ededc21146d93d131e744f',
        files={str(p):sha(p) for p in [path,path2]},synthetic_only=True,
        predictor_argument_witness=observed,wrong_offdiagonal_inputs=6,
        source_target_A=float(signal['A']),paper_leader_expected_target_A=.02/3,
        row_normalized_matrix_hermitian=bool(np.allclose(row,row.conj().T)),
        source_eigh_eigenpair_residual=original_error,
        corrected_similarity_eigenpair_residual=correct_error,
        source_update_code='63BDay;not paper2calendar months',
        native_model_policy='Paper-direction predictor and mathematically validRW eigensolve;explicit local adaptation',
        no_source_backtest_or_Nav_executed=True))
    print('Source witnesses confirmed:6offdiagonal predictor inputs;non-Hermitian eigh residual',original_error)


if __name__=='__main__':main()
