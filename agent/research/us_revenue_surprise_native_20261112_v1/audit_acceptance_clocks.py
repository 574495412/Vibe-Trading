"""Compare already-cached original annual headers with supplied metadata."""
from collections import Counter
from pathlib import Path
import pandas as pd
from common import HERE,read,save,sha
from backtest.loaders.sec_filing_headers import parse_filing_header
from research.reported_shares_inputs_20261105_v1.build import filings


def main():
    source=HERE.parent/'industry_peer_native_20261111_v1/capture_headers_v1.json'
    rows=read(source)['rows'];result=[];counts=Counter();deps={str(source):sha(source)}
    for r in rows:
        p=Path(r['path']);assert sha(p)==r['sha256'];deps[str(p)]=r['sha256']
        header=parse_filing_header(p.read_bytes(),cik=r['cik'],accession=r['accession'])
        metadata=filings(HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/r['cik'],deps)
        match=[m for m in metadata if m['accessionNumber']==r['accession']];assert len(match)==1
        supplied=pd.Timestamp(match[0]['acceptanceDateTime']);actual=pd.Timestamp(header['acceptance_utc']);delta=(supplied-actual).total_seconds();counts[str(delta)]+=1
        result.append(dict(cik=r['cik'],accession=r['accession'],header_source=str(p),header_utc=actual.isoformat(),metadata_literal=supplied.isoformat(),metadata_minus_original_seconds=delta))
    save(HERE/'acceptance_clock_audit.json',dict(scope='498alreadycached2022annualanchorheaders;notallquarterlyfilings',count=len(result),offset_seconds_histogram=dict(counts),mismatches=[r for r in result if r['metadata_minus_original_seconds']!=0],all_rows=result,dependencies=deps,quarterly_clock_certification=False,need='Original filing/index acceptance clocks peractualaccession;never infer all filings from one company offset',financial_accounts_or_factors_changed=False,new_network_requests=0))
    print('CLOCK_AUDIT',len(result),dict(counts),flush=True)


if __name__=='__main__':main()
