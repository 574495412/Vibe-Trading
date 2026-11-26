"""Seal terminal native/model/audit evidence, excluding mutable working DBs."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    f=read(HERE/'implementation_freeze.json');s=read(HERE/'final_status.json')
    assert s['actual_new_native_accounts']==s['complete_accounts']==s['actual_initial_benches']==8
    assert not s['goal_complete'] and s['new_factor_analysis_calls']==s['new_Registry_definitions']==0
    for group in ['owner_hashes','input_hashes']:
        for name,digest in f[group].items():assert sha(name)==digest,name
    af=read(HERE/'account_implementation_freeze.json')
    for name,digest in af['hashes'].items():assert sha(name)==digest,name
    for row in read(HERE/'native_document_readback.json')['receipts']:
        assert row['result']['status']=='ok' and not row['result']['truncated']
    past={}
    for name in ['inout_macro_source_native_20261115_v1','markov_regime_source_native_20261115_v1','markov_regime_source_native_20261116_v2']:
        folder=HERE.parent/name;m=read(folder/'evidence_manifest.json')
        for file,digest in m['files'].items():assert sha(folder/file)==digest,(name,file)
        past[name]=dict(manifest_sha256=sha(folder/'evidence_manifest.json'),verified_files=len(m['files']))
    (HERE/'prior_failure_custody_readback.json').write_text(json.dumps(past,indent=2)+'\n')
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(p.relative_to(HERE)):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and p.name not in excluded}
    manifest=dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        dependencies={**f['owner_hashes'],**f['input_hashes'],**af['hashes']},actual_native_accounts=8,actual_initial_benches=8,
        source_model_endpoints=877,reused_fits=876,gap_recomputation=1,validation_refits=6,new_FA=0,new_Registry=0,
        historical_failures_preserved=past,goal_complete=False)
    (HERE/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for name,digest in files.items():assert sha(HERE/name)==digest,name
    print('SEALED_MARKOV_NATIVE_ECONOMIC_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
