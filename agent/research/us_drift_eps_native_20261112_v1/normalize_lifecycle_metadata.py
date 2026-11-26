"""Correct inherited lifecycle description through native SDM;no financial edits."""
import os,json,sqlite3
from pathlib import Path
from common import HERE,read,save,sha

def main():
 out=HERE/'runtime/accounts_v1';files=[Path(a['run_dir'])/'artifacts'/name for a in read(out/'accounts.json') for name in ['equity.csv','positions.csv','target_positions.csv','fills.jsonl']];before={str(p):sha(p) for p in files}
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.strategy_store._shared import get_store
 from src.tools.sdm_status_tool import SdmStatusTool
 assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:ids=[r[0] for r in db.execute('SELECT id FROM artifacts')]
 receipts=[]
 for aid in ids:
  r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=aid,reason='Frozen drift-adjusted SEC basic EPS research;failed target or diagnostic control;no promotion'))
  assert r['status']=='ok';receipts.append(r)
 assert before=={str(p):sha(p) for p in files}
 save(HERE/'metadata_label_correction.json',dict(reason='Inherited generic disable reason said share-volume;corrected description through native API after completion',financial_artifact_hashes_unchanged=before,receipts=receipts,no_financial_rerun_or_rule_change=True))
if __name__=='__main__':main()
