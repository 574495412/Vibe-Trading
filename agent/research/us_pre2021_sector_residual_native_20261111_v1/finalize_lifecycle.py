"""Close isolated research clones and correct inherited descriptive metadata."""
import os
import sys
import json
from dataclasses import asdict,replace
from common import HERE,read,save


def main():
    batch=HERE/'runtime'/sys.argv[1]
    os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/'strategy_store.db'),
        VIBE_TRADING_HYPOTHESES_PATH=str(batch/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(batch),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    store=get_store();assert store.db_path.resolve()==(batch/'strategy_store.db').resolve()
    if not (batch/'hypotheses_before_metadata_review.json').exists():
        (batch/'hypotheses_before_metadata_review.json').write_bytes((batch/'hypotheses.json').read_bytes())
    protocol=read(HERE/'protocol.json');out=[]
    factor_ids=[x['artifact_id'] for x in read(batch/'factor_registration.json')['factors']]
    rows=read(batch/'accounts.json')
    for artifact_id in factor_ids+[x['artifact_id'] for x in rows]:
        before=store.get_artifact(artifact_id);old=asdict(before)
        corrected=replace(before,source_paper='Existing Registry components and Alphalens-inspired sector-residual combination; local long-only research')
        after=store.update_artifact(corrected);assert after is not None
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact_id,
            reason='Historical research only. Original and sector-residual predictive gates fail; joint economic improvement not established.'))
        assert disabled['status']=='ok',disabled
        out.append(dict(artifact_id=artifact_id,before=old,after=asdict(store.get_artifact(artifact_id)),disable_receipt=disabled))
    hypotheses=[]
    for row in rows:
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected',
            thesis='Test whether removing fixed2020 sector common score variation improves the unchanged three-factor native account; full is the unmodified control.',
            signal_definition=protocol['policies'][row['policy']],
            invalidation_notes='Completed historical comparison; predictive gate failed. Residual candidate fails joint cross-window economic gate. Full is a control only. Metadata corrects inherited risk-budget boilerplate; no financial input or frozen rule changed.'))
        assert result['status']=='ok',result;hypotheses.append(result)
    save(batch/'metadata_review.json',dict(reason='Correct inherited risk-budget descriptive boilerplate through native APIs; initial creation receipts preserved',artifacts=out,hypotheses=hypotheses,financial_inputs_changed=False))
    save(batch/'research_artifacts_disabled.json',[x['artifact_id'] for x in out])
    print('CLOSED',len(out),'isolated clones;corrected descriptive metadata;financial inputs unchanged')


if __name__=='__main__':main()
