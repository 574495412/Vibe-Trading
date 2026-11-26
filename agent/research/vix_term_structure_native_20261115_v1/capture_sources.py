"""Pin transparent reference rules and original Cboe bytes before economics."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'source_receipts.json').exists()
    repo='Filip303/Simple-Strategy';plan=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_requests=True,reference_repo=repo,reference_only_not_proven_mature=True,read_only_do_not_execute_reference_code=True,financial_sources=['https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv','https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv'],no_stock_dividend_or_corporate_action_requests=True)
    save(HERE/'capture_plan.json',plan);(HERE/'references').mkdir();receipts=[]
    def get(url,path):
        r=throttled_get(url,host_key='source_capture',min_interval=.5,timeout=40);r.raise_for_status();path.write_bytes(r.content)
        receipts.append(dict(url=url,final_url=r.url,status=r.status_code,path=str(path),sha256=sha(path),bytes=len(r.content),captured_at=datetime.now(timezone.utc).isoformat()));save(HERE/'source_receipts.json',receipts);return r
    metadata=get(f'https://api.github.com/repos/{repo}',HERE/'references/github_repo.json').json()
    commit=get(f'https://api.github.com/repos/{repo}/commits/{metadata["default_branch"]}',HERE/'references/github_commit.json').json()['sha']
    tree=get(f'https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1',HERE/'references/github_tree.json').json();assert not tree['truncated']
    for file in ['README.md','strategy.py']:
        get(f'https://raw.githubusercontent.com/{repo}/{commit}/{file}',HERE/'references'/file)
        entry=next(x for x in tree['tree']if x['path']==file);raw=(HERE/'references'/file).read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==entry['sha']
    save(HERE/'source_pin.json',dict(commit=commit,repository=repo,license=metadata.get('license'),source_quality='Small reference,not demonstrated mature or independently profitable;no code copied/executed',rule='Previous-observation VIX3M/VIX>1.0 gate;source10%RVtarget/2x cap/1bp synthetic costs not adopted'))
    # Separate source-data phase is frozen before inspecting index values.
    save(HERE/'index_capture_freeze.json',dict(before_index_requests=True,threshold=1.0,direction='risk_on_if_three_month_over_spot_strictly_above1',availability='Prior XNYS observation whose modeled17:15NYavailability is before actual decision close;nextopen execution;no same-close availability claim',never_fill_missing=True,unknown_aborts_account_admission=True))
    for symbol,url in zip(['VIX','VIX3M'],plan['financial_sources']):get(url,HERE/'references'/(symbol+'_History.csv'))
    print('VIX_TERM_SOURCES_CAPTURED',commit,len(receipts),'GETs',flush=True)
if __name__=='__main__':main()
