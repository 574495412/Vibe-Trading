"""Reuse exact source bytes and score fields; no new price/factor computation."""
from pathlib import Path
from copy import deepcopy
from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for v in p['inputs'].values():assert sha(v['path'])==v['sha256'],v['path']
    for cohort in p['cohorts']:
        source=Path(p['inputs'][cohort+'_prepared']['path']);original=read(source);item=deepcopy(original['markets']['US'])
        for name,digest in original['source_and_input_hashes'].items():assert sha(name)==digest,name
        for name,digest in item['input_hashes'].items():assert sha(name)==digest,name
        item['score_policy']='full'
        out=HERE/'runtime'/f'inputs_{cohort}';out.mkdir(parents=True,exist_ok=False)
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes={**original['source_and_input_hashes'],**{v['path']:v['sha256'] for v in p['inputs'].values()}},markets={'US':item}))
        save(out/'protocol.json',p)
        (out/'factor_receipts.json').write_bytes(Path(p['inputs'][cohort+'_factor_receipts']['path']).read_bytes())
        save(out/'prior_full_accounts.json',read(p['inputs'][cohort+'_accounts']['path']))
        print('PREPARED',cohort,'same exact quote files',len(item['input_hashes']),'same field score_monthly_full;all4 arms',flush=True)
    save(HERE/'preparation.json',dict(new_market_requests=0,new_factor_analysis_calls=0,reused_native_factor_receipts=120,new_cashflow_or_event_fetches=0,score_field='score_monthly_full',all_arms_same_score_and_input_hashes=True))

if __name__=='__main__':main()
