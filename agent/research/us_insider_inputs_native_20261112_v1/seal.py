"""Seal input-only progress;never manufacture factor/account completion."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def main():
 assert not (HERE/'evidence_manifest.json').exists();cache={}
 def sha(p):
  p=Path(p);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
  return cache[key]
 files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['seal.log','evidence_manifest.json']};archives={h:p for p,h in files.items()};refs={};versions=[]
 def add(mapping):
  for p,h in mapping.items():
   if Path(p).exists() and sha(p)==h:refs[p]=h
   else:
    archive=archives.get(h);assert archive,('Missing exact source version',p,h);refs[archive]=h;versions.append(dict(original_path=p,expected_sha256=h,archive=archive))
 checkpoint=read(HERE/'input_checkpoint.json');add(checkpoint['sources']);assert sha(checkpoint['native_implementation'])==checkpoint['native_implementation_sha256'];refs[checkpoint['native_implementation']]=checkpoint['native_implementation_sha256']
 add(read(HERE/'family_audit_plan.json')['dependencies']);add(read(HERE/'workflow_owners.json')['source_hashes'])
 for r in read(HERE/'source_version_archives.json'):assert sha(r['archive'])==r['old_sha256']
 main=read(HERE/'archive_receipts.json');warm=read(HERE/'warmup_receipts.json');assert len(main)==16 and len(warm)==11
 names=[]
 for record in main+warm:
  assert record['status']=='CAPTURED';receipt=record['receipt'];assert receipt['status']=='CAPTURED' and receipt['http_status']==200 and sha(receipt['path'])==receipt['sha256']
  assert read(Path(receipt['path']).with_suffix('.zip.receipt.json'))==receipt;refs[receipt['path']]=receipt['sha256'];names.append(record['quarter'])
 expected=[f'{y}q{q}' for y in range(2020,2027) for q in range(1,5) if y<2026 or q<=3];assert sorted(names)==expected
 data=read(HERE/'input_quality.json');verified=read(HERE/'independent_verification.json');milestones=read(HERE/'milestones.json')
 assert data['native_family_counts']['submissions']==782746 and data['native_family_counts']['nonderivative_transactions']==1171077 and data['native_family_counts']['original_form4_coded_P']==95051
 assert data['relevant_coded_P_rows']==3669 and len(data['windows'])==42 and not data['amendment_reconciliation_complete'] and not data['reported_value_currency_certified']
 assert verified['independent_stdlib_source_rows_checked']==2799437 and verified['all_native_family_counts_match'] and verified['independent_relevant_row_fields_checked']==3669 and verified['independent_exact_reported_products_checked']==3665 and verified['independent_filing_windows_checked']==42
 assert verified['no_guessed_year_repair'] and verified['source_year0024_records_retained_unknown']==2
 assert '14 passed' in (HERE/'tests_final.log').read_text()
 checks=read(HERE/'original_filing_checks.json')['checks'];assert len(checks)==2 and all(r['status']=='ORIGINAL_XML_SAMPLE_STRUCTURAL_FIELDS_MATCH' and r['non_numeric_transaction_fields_matched'] and r['compatible_with_declared_two_decimal_precision'] and not r['numeric_values_exact'] for r in checks)
 assert read(HERE/'original_filing_check_plan.json')['rows']==read(HERE/'original_filing_check_plan_v2.json')['rows']
 assert (HERE/'runtime/original_check_failure/crosscheck_filings.log').exists() and (HERE/'runtime/raw_verification_initial_failure/verify_raw.log').exists()
 paper=read(HERE/'paper_primary_receipt.json');assert paper['status']==200 and sha(paper['path'])==paper['sha256'] and sha(paper['extracted_text_path'])==paper['extracted_text_sha256'] and not paper['full_document_read']
 assert read(HERE/'paper_access_receipt.json')['status']==403
 for r in read(HERE/'source_receipts.json')+read(HERE/'original_filing_receipts.json'):
  if r.get('status') is not None:assert r['status']==200 and sha(r['path'])==r['sha256']
 for key in ['new_factor_registrations','new_factor_analysis_calls','new_return_labels','new_native_accounts','new_initial_bench_rows','actor_classifications_computed','orders_submitted','services_changed']:assert milestones[key]==0
 assert not milestones['goal_complete'] and not milestones['combined_actor_history_reconciled']
 for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/backtest/loaders/sec_insider.py',ROOT/'agent/tests/test_sec_insider.py',ROOT/'agent/tests/test_http_streaming.py',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:refs[str(p)]=sha(p)
 manifest=dict(files=files,dependencies=refs,exact_prior_source_versions=versions,checkpoint_complete=True,broader_goal_complete=False,official_quarters_captured=27,primary_family_quarters_independently_reconciled=16,warmup_quarters_schema_checked=11,combined27quarter_actor_history_unperformed=True,independent_source_rows_checked=2799437,targeted_tests_passed=14,original_XML_samples_structurally_matched=2,original_XML_samples_with_numeric_precision_difference=2,original_raw_source_values_preserved=True,amendments_joint_reporting_currency_precision_and_vintage_limits_retained=True,new_factor_registrations=0,new_factor_analysis_calls=0,new_return_labels=0,new_native_accounts=0,new_initial_benches=0,production_eligible=False,independent_oos=False,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0)
 (HERE/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('SEALED_INSIDER_INPUTS',len(files),'files',len(refs),'refs;27official quarters,14tests;no factor/return/account claim;goal incomplete',flush=True)
if __name__=='__main__':main()
