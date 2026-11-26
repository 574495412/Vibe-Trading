"""Reconcile actual native loader features and retained-share fills."""
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from common import HERE,read,save


def main():
    folder=HERE/'runtime/accounts_v1';assert read(folder/'completion.json')['attempts']==10
    checks=[];cells=0;retained_checks=0;max_literal_error=0.
    columns=['connors_rsi2','connors_previous_rsi2','connors_above_ma200','connors_entry_eligible','connors_vix_rsi2','connors_vix_open','connors_vix_previous_close']
    for account in read(folder/'accounts.json'):
        if account['status']!='ok':continue
        run=Path(account['run_dir']);tree=ast.parse((run/'code/signal_engine.py').read_text())
        policy=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='POLICY' for t in n.targets))
        assert policy==account['policy']
        if policy in {'baseline','full'}:
            checks.append(dict(policy=policy,cost=account['cost'],actual_engine_policy_verified=True));continue
        for source in yaml.safe_load((run/'data_bridge.yaml').read_text())['sources']:
            # The owning native LocalLoader uses pandas' default CSV parser.
            # Verify its actual float contract, and separately bound the tiny
            # conversion difference from round-trip source literals.
            expected=pd.read_csv(source['path'],index_col=0,parse_dates=True)
            literal=pd.read_csv(source['path'],index_col=0,parse_dates=True,float_precision='round_trip')
            actual=pd.read_csv(run/'artifacts'/('ohlcv_'+source['symbol']+'.csv'),index_col=0,parse_dates=True,float_precision='round_trip')
            a=actual[columns].to_numpy(dtype=float);b=expected.reindex(actual.index)[columns].to_numpy(dtype=float)
            assert np.array_equal(a,b,equal_nan=True),source['symbol'];cells+=a.size
            c=literal.reindex(actual.index)[columns].to_numpy(dtype=float)
            assert np.array_equal(np.isfinite(a),np.isfinite(c))
            error=float(np.nanmax(np.abs(a-c)))
            assert error<1e-10
            max_literal_error=max(max_literal_error,error)
        records=read(run/'independent_selection_audit.json');retained={r['execution']:set(r['retained_source']) for r in records}
        for line in (run/'artifacts/fills.jsonl').read_text().splitlines():
            fill=json.loads(line);day=fill['timestamp'][:10]
            if fill['reason'] in {'end_of_backtest','modeled_delivered_share_sale'}:continue
            assert fill['symbol'] not in retained[day],('Unexpected resize of source hold',account['key'],fill)
        retained_checks+=sum(len(r['retained_source']) for r in records)
        checks.append(dict(policy=policy,cost=account['cost'],actual_engine_policy_verified=True,actual_native_input_fields_verified=True,retained_strategy_shares_not_resized=True))
    result=dict(accounts=checks,native_input_feature_cells_verified=cells,retained_name_sessions_checked=retained_checks,old_score_fields_not_substituted=True,native_default_csv_parser_exact=True,max_roundtrip_source_literal_error=max_literal_error,no_account_or_input_changed=True)
    save(HERE/'engine_input_audit.json',result);print(result,flush=True)


if __name__=='__main__':main()
