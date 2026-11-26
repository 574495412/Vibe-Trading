"""Close native research records and seal the cash-account evidence."""
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys

from common import HERE,read,save,sha

DATA=HERE


def finalize(folder):
    verified=read(folder/"verified.json")
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_HYPOTHESES_PATH=str(folder/"hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/"strategy_store.db"))
    from src.config.accessor import reset_env_config
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    reset_env_config()
    assert get_store().db_path.resolve()==folder/"strategy_store.db"
    with sqlite3.connect((folder/"strategy_store.db").as_uri()+"?mode=ro",uri=True) as db:
        artifacts=db.execute("select id from artifacts").fetchall()
    db.close()
    updated=[]
    for row in verified["accounts"]:
        status="exploring" if row["policy"]=="baseline" else "rejected"
        receipt=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row["hypothesis_id"],status=status,
            invalidation_notes="Fixed source-defined skewness combinations failed their predeclared research gates; retain all native results."))
        assert receipt["status"]=="ok"
        updated.append(receipt)
    disabled=[json.loads(SdmStatusTool().execute(action="disable",artifact_id=artifact,reason="Historical research only"))
              for (artifact,) in artifacts]
    assert all(r["status"]=="ok" for r in disabled)
    save(folder/"lifecycle_receipts.json",dict(hypotheses=updated,artifacts=disabled))
    with sqlite3.connect(folder/"strategy_store.db") as db:
        assert db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]==0
    db.close()
    with sqlite3.connect((folder/"strategy_store.db").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        assert db.execute("select distinct status from artifacts").fetchall()==[("disabled",)]
        assert db.execute("select count(*) from bench_history").fetchone()[0]==verified["actual_benches"]
    db.close()


if __name__=="__main__":
    assert len(sys.argv)==2 and sys.argv[1] in ("US_recent", "HK")
    finalize(HERE/"runtime"/f"accounts_{sys.argv[1]}_v1")
