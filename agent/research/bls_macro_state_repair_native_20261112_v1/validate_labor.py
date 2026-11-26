"""Independently check narrative unemployment against the first Table A-1 row."""
from pathlib import Path
import re
import pandas as pd
from common import HERE,read,save,sha

def main():
    values=pd.read_csv(HERE/'runtime/inputs_recent/original_release_values.csv');records=[]
    for source in read(HERE/'capture_progress.json')['receipts']:
        if source['status']!=200 or source['kind']!='empsit':continue
        assert sha(source['path'])==source['sha256']
        text=Path(source['path']).read_text();start=text.find('Table A-1.')
        match=re.search(r'Unemployment rate\s+([\d.\s,\-()+|]+)',text[start:],re.I) if start>=0 else None
        numbers=re.findall(r'\d+(?:\.\d+)?',match[1]) if match else []
        expected=values.loc[(values.source_url==source['url'])&values.series_id.eq('UNRATE'),'value'].iloc[0]
        measured=float(numbers[-1]) if len(numbers)>=3 else None
        records.append(dict(source_url=source['url'],narrative_unrate=float(expected),table_a1_unrate=measured,
            match=bool(measured is not None and abs(expected-measured)<1e-10)))
    passed=len(records)==56 and all(r['match'] for r in records)
    save(HERE/'labor_independent_table_check.json',dict(records=records,all_56_match=passed,role='Independent TableA1 path versus narrative extraction;no value replacement',script_sha256=sha(__file__)))
    print('UNRATE_TABLE_CHECK',sum(r['match'] for r in records),'/',len(records),flush=True)
    assert passed,[r for r in records if not r['match']]

if __name__=='__main__':main()
