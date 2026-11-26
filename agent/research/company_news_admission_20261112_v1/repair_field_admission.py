"""Repair person/organization ordinal error from unchanged captured zip files."""
from pathlib import Path
import csv,hashlib,json,zipfile
from parse_gkg import parse
H=Path(__file__).resolve().parent
old=H/'runtime/initial_field_index_error';old.mkdir(exist_ok=False)
for name in ['capture.py','capture_receipts.json','capture.log','admission_result.json']:(old/name).write_bytes((H/name).read_bytes())
for path in (H/'runtime').glob('*_metadata.csv'):path.rename(old/path.name)
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
receipts=json.loads((H/'capture_receipts.json').read_text());comparisons=[]
for receipt in receipts:
    if receipt.get('status')!=200 or not receipt['url'].endswith('.zip'):continue
    path=Path(receipt['path']);assert hashlib.sha256(path.read_bytes()).hexdigest()==receipt['sha256'];stamp=path.name[:14]
    with zipfile.ZipFile(path) as z:
        assert len(z.namelist())==1;records=parse(z.read(z.namelist()[0]).decode('utf-8'),stamp)
    assert len(records)==receipt['rows']
    for key in ['rows_with_organizations','rows_with_enhanced_organizations']:
        field='organizations' if key=='rows_with_organizations' else 'enhanced_organizations';count=sum(bool(r[field]) for r in records)
        comparisons.append(dict(batch=stamp,field=field,wrong_person_count=receipt[key],correct_organization_count=count));receipt[key]=count
    receipt['sample_records']=records[:2]
    with (H/'runtime'/(stamp+'_metadata.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
save(H/'capture_receipts.json',receipts)
result=json.loads((H/'admission_result.json').read_text());result.update(organization_field_mapping_corrected=True,source_archives_unchanged=True,prior_field_error_retained=str(old),field_checks=comparisons)
save(H/'admission_result.json',result)
p=H/'capture.py';s=p.read_text().replace("organizations=row[11],enhanced_organizations=row[12]","organizations=row[13],enhanced_organizations=row[14]");p.write_text(s)
save(H/'field_correction_receipt.json',dict(error='Initial probe labeled persons fields11/12 as organizations;codebook requires13/14',before_any_factor_or_return_use=True,prior_evidence_retained=str(old),source_archives_unchanged=True,no_new_requests=True,checks=comparisons))
print(json.dumps(comparisons,indent=2))
