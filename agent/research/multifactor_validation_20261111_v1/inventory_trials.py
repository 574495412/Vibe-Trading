"""Read-only partial inventory; records/unique code are not independent trials."""
import hashlib
import json
import sqlite3
from pathlib import Path
from common import HERE,read,save,sha


def main():
    paths=sorted(HERE.parent.glob('*/runtime/*/strategy_store.db'))
    stores=[];records=[];code=set()
    us_names={'equity_us','sp500','us_equity','us','equity_us,equity_hk','cash_equity_us'}
    for path in paths:
        row={'path':str(path)}
        try:
            with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.25) as db:
                db.row_factory=sqlite3.Row;db.execute('BEGIN')
                columns={r[1] for r in db.execute('pragma table_info(artifacts)')}
                if not {'id','type','universe','signal_engine_path'} <= columns:
                    row['status']='unsupported_schema';stores.append(row);continue
                source=[dict(r) for r in db.execute('select id,type,name,universe,signal_engine_path from artifacts')]
                row.update(status='read_snapshot',artifacts=len(source),rows_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest())
                for record in source:
                    if record['type']!='strategy' or (record['universe'] or '').lower().strip() not in us_names:continue
                    engine=Path(record['signal_engine_path']) if record['signal_engine_path'] else None
                    digest=sha(engine) if engine and engine.is_file() else None
                    if digest:code.add(digest)
                    records.append({'store':str(path),**record,'current_engine_bytes_sha256':digest})
        except Exception as exc:
            row.update(status='unavailable',error_type=type(exc).__name__)
        stores.append(row)
    result={'scope':'Shallow project research */runtime/*/strategy_store.db only, read-only snapshots',
            'stores':stores,'us_strategy_records':len(records),'distinct_current_engine_source_bytes':len(code),'records':records,
            'complete_historical_search':False,'effective_independent_trial_count':None,
            'limits':['Excluded deeper/older/other-workspace stores and never-registered experiments',
                      'Fees/claim scenarios, duplicate models, windows and source revisions are correlated records',
                      'Code hashes distinguish current bytes, not economically independent hypotheses',
                      'Not a count calibrated for a global selection-adjusted confidence interval']}
    save(HERE/'runtime/trial_inventory.json',result)
    print('INVENTORY',len(paths),'stores;',len(records),'US strategy records;',len(code),'source byte hashes; effective trials UNKNOWN',flush=True)


if __name__=='__main__':main()
