"""Public Git transport pin and raw sources after API rate-limit rejection."""
from capture_sources import HERE,sha,save,throttled_get,datetime,timezone
def main():
    assert not(HERE/'source_receipts.json').exists()
    commit='72c0344217109e67aff442803d9df65a9e1b01ae'
    save(HERE/'capture_recovery_plan.json',dict(before_recovery_HTTP=True,initial_process=dict(session_id=96935,actual_exit_code=1,HTTP_status=403,reason='GitHubAPIrate limit,no API retry'),public_git_pin=dict(command='git ls-remote https://github.com/Filip303/Simple-Strategy.git HEAD',session_id=34155,actual_exit_code=0,stdout=commit+'\tHEAD'),commit=commit,code_copy_or_execution=False))
    receipts=[]
    def get(url,path):
        r=throttled_get(url,host_key='source_capture',min_interval=.5,timeout=40);r.raise_for_status();path.write_bytes(r.content)
        receipts.append(dict(url=url,final_url=r.url,status=r.status_code,path=str(path),sha256=sha(path),bytes=len(r.content),captured_at=datetime.now(timezone.utc).isoformat()));save(HERE/'source_receipts.json',receipts)
    for file in ['README.md','strategy.py']:get(f'https://raw.githubusercontent.com/Filip303/Simple-Strategy/{commit}/{file}',HERE/'references'/file)
    save(HERE/'source_pin.json',dict(commit=commit,repository='Filip303/Simple-Strategy',license='No license verified;read/archive only,do not copy code',source_quality='Small transparent reference,not proven mature/independently profitable',rule='Previous-observation VIX3M/VIX>1.0 gate;sourcevoltarget10percent/2xcap/1bpsyntheticcosts not adopted',pin_transport='Public git ls-remote,no GitHubAPI retry',git_blob_identity_not_claimed=True))
    save(HERE/'index_capture_freeze.json',dict(before_index_requests=True,threshold=1.0,direction='risk_on_if_three_month_over_spot_strictly_above1',availability='Immediately prior XNYS row,modeled17:15NY availability,actualclose cutoff,nextopen execution',missing_never_filled=True,unknown_aborts_all_account_admission=True))
    for symbol in ['VIX','VIX3M']:get(f'https://cdn.cboe.com/api/global/us_indices/daily_prices/{symbol}_History.csv',HERE/'references'/(symbol+'_History.csv'))
    print('RECOVERY_SOURCES_CAPTURED',commit,len(receipts),'HTTP200',flush=True)
if __name__=='__main__':main()
