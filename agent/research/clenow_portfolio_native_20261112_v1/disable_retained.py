"""Disable isolated research clones from retained attempts through native SDM."""
import argparse,os,json,sqlite3,subprocess,sys
from common import HERE,save

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--batch');args=parser.parse_args()
 if not args.batch:
  for batch in ['accounts_v1','accounts_v2','accounts_v3','accounts_v4']:
   subprocess.run([sys.executable,__file__,'--batch',batch],check=True)
  return
 out=HERE/'runtime'/args.batch
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
 # Set environment before importing the process-wide native store singleton.
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.strategy_store._shared import get_store
 from src.tools.sdm_status_tool import SdmStatusTool
 assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:rows=db.execute('SELECT id,status FROM artifacts').fetchall()
 receipts=[]
 for aid,status in rows:
  if status=='disabled':continue
  result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=aid,reason='Historical diagnostic or failed native attempt;no promotion,old failure evidence preserved'))
  assert result['status']=='ok';receipts.append(dict(batch=args.batch,artifact_id=aid,result=result))
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
 save(out/'final_disable_receipts.json',receipts)
 print('DISABLED_RESEARCH_CLONES',args.batch,len(receipts))
if __name__=='__main__':main()
