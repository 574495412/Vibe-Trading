"""Prepare exposure inputs only; stock returns remain native engine evidence."""
from pathlib import Path
import importlib.util
import sys
import pandas as pd
import exchange_calendars as xcals
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    paths={k:Path(v['path']) for k,v in protocol['inputs'].items()}
    for v in protocol['inputs'].values():assert sha(v['path'])==v['sha256'],v['path']
    owner=STUDIES/'equity_variance_budget_native_20261111_v1/stage.py'
    spec=importlib.util.spec_from_file_location('existing_budget_stage',owner)
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    from src.quantlib.volatility_budget import monthly_variance_budget,prewindow_constant
    daily,_=helper.source_inputs(paths,'US')
    model=monthly_variance_budget(daily)
    audit=helper.scalar_check(daily,model)
    for cohort,rules in protocol['cohorts'].items():
        source=paths[rules['prepared_input']]
        prep=read(source);item=prep['markets']['US']
        for p,h in prep['source_and_input_hashes'].items():assert sha(p)==h,p
        decisions=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
        executions=pd.DatetimeIndex(item['calendars']['monthly']['executions'])
        assert list(executions)==[xcals.get_calendar('XNYS').next_session(d) for d in decisions]
        periods=decisions.to_period('M')
        last=daily.groupby(daily.index.to_period('M')).apply(lambda v:v.index[-1])
        assert list(last.reindex(periods))==list(decisions)
        constant=prewindow_constant(model.adaptive,periods[0])
        values=model.reindex(periods).reset_index(drop=True)
        assert values.notna().all().all()
        altered=daily.copy();pivot=decisions[len(decisions)//2];altered.loc[altered.index>pivot]*=1.7
        other=monthly_variance_budget(altered)
        pd.testing.assert_frame_equal(model.loc[:pivot.to_period('M')],other.loc[:pivot.to_period('M')],check_exact=True)
        assert prewindow_constant(other.adaptive,periods[0])==constant
        values.insert(0,'decision',decisions.strftime('%Y-%m-%d'))
        values.insert(1,'execution',executions.strftime('%Y-%m-%d'));values['constant']=constant
        out=HERE/'runtime'/f'inputs_{cohort}';out.mkdir(parents=True,exist_ok=False)
        values.to_csv(out/'budget_schedule.csv',index=False)
        model.to_csv(out/'monthly_variance_model.csv',index_label='month')
        original=read(paths[cohort+'_accounts'])
        accounts=original['completed_accounts'] if cohort=='early' else original['final_accounts']
        baseline=[a for a in accounts if a['policy']=='combined']
        assert len(baseline)==2 and all(a['complete'] for a in baseline)
        save(out/'prior_full_accounts.json',baseline)
        diagnostics=source.parent/'factor_receipts.json'
        save(out/'factor_receipts.json',read(diagnostics) if diagnostics.exists() else read(source.parent/'screen_summary.json'))
        item.update(budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),score_policy='combined',
            prior_run=next(a['run_dir'] for a in baseline if a['cost']=='standard'))
        deps=dict(prep['source_and_input_hashes'])
        deps.update({v['path']:v['sha256'] for v in protocol['inputs'].values()})
        for p in [Path(__file__),owner,out/'budget_schedule.csv',out/'prior_full_accounts.json']:
            deps[str(p)]=sha(p)
        (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
        save(out/'variance_verification.json',dict(cohort=cohort,constant=constant,min_adaptive=float(values.adaptive.min()),
            mean_adaptive=float(values.adaptive.mean()),future_perturbation_invariant=True,
            first_calibration_month=str(periods[0]-12),last_calibration_month=str(periods[0]-1),**audit))
        print('PREPARED',cohort,len(values),'decisions,constant',constant,flush=True)


if __name__=='__main__':main()
