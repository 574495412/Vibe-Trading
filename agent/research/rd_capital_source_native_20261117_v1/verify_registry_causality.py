"""Actual changed future outputs, beyond the original unit-scaling probe."""
from pathlib import Path
import pandas as pd
import numpy as np
from common import HERE,read,save,panel
from src.factors.registry import Registry


def main():
    out=HERE/'runtime_v2';p=read(HERE/'protocol.json')
    fields={'fund:'+path.stem:panel(path)for path in out.glob('rdcap_*.csv')}
    assert len(fields)==7
    base=panel(p['inputs']['baseline']['path']);expected=panel(out/'raw.csv');registry=Registry()
    full=registry.compute(p['factor_id'],fields).where(base.notna())
    pd.testing.assert_frame_equal(full,expected,check_exact=True)
    probes=[]
    for stop in [base.index[6],base.index[20],base.index[34]]:
        changed={k:v.copy()for k,v in fields.items()}
        for key,values in changed.items():
            if key.startswith('fund:rdcap_rd'):values.loc[values.index>stop]*=13
        actual=registry.compute(p['factor_id'],changed).where(base.notna())
        truncated=registry.compute(p['factor_id'],{k:v.loc[:stop]for k,v in fields.items()}).where(base.loc[:stop].notna())
        pd.testing.assert_frame_equal(expected.loc[:stop],actual.loc[:stop],check_exact=True)
        pd.testing.assert_frame_equal(expected.loc[:stop],truncated,check_exact=True)
        future=actual.loc[actual.index>stop];old=expected.loc[expected.index>stop]
        changed_outputs=int((future.notna()&old.notna()&future.ne(old)).sum().sum())
        assert changed_outputs>0
        probes.append(dict(cutoff=str(stop.date()),past_cells_each_comparison=truncated.size,
            actual_future_factor_outputs_changed=changed_outputs,only_future_rd_changed=True))
    save(HERE/'Registry_actual_future_verification.json',dict(original_probe_limitation='Allfields scaling preserves R&D/assets ratio;kept as unit-scaling test,not evidence of future economic-output perturbation',
        supplemental_probes=probes,supplemental_Registry_calls=7,total_native_Registry_calls=14,
        first_factor_full_output_exact=True,goal_complete=False))
    print('ACTUAL_FUTURE_REGISTRY_CHECKS',probes,flush=True)


if __name__=='__main__':main()
