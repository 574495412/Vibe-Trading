"""Read-only structural admission audit; no prices, signals or economic selection."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import csv
import hashlib
import json

HERE=Path(__file__).resolve().parent


def read_csv(name):
    with (HERE/name).open(newline='') as f:
        return list(csv.DictReader(f))


def main():
    capture=json.loads((HERE/'capture.json').read_text())
    for name,receipt in capture['extracted_allowlist'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=receipt['sha256']:
            raise ValueError('Captured file changed')
    name='S&P 500 Historical Components & Changes (Updated).csv'
    rows=read_csv(name); dates=[r['date'] for r in rows]
    parsed={r['date']:r['tickers'].split(',') for r in rows}
    duplicate_dates=[d for d,n in Counter(dates).items() if n>1]
    duplicates={d:[s for s,n in Counter(t).items() if n>1] for d,t in parsed.items() if len(t)!=len(set(t))}
    empty={d:t.count('') for d,t in parsed.items() if '' in t}
    cutoff='2022-12-30'; source_date=max(d for d in parsed if d<=cutoff); target=set(parsed[source_date])
    intervals=read_csv('sp500_ticker_start_end.csv')
    inclusive={r['ticker'] for r in intervals if r['start_date']<=cutoff and (not r['end_date'] or r['end_date']>=cutoff)}
    exclusive={r['ticker'] for r in intervals if r['start_date']<=cutoff and (not r['end_date'] or r['end_date']>cutoff)}
    current=read_csv('sp500.csv'); current_symbols={r['Symbol'] for r in current}
    result={'created_at_utc':datetime.now(timezone.utc).isoformat(),'commit':capture['commit'],
        'source_rows':len(rows),'first_source_date':min(dates),'last_source_date':max(dates),
        'dates_ascending':dates==sorted(dates),'duplicate_dates':duplicate_dates,'duplicate_tickers':duplicates,
        'empty_tickers':empty,'minimum_member_count':min(map(len,parsed.values())),
        'maximum_member_count':max(map(len,parsed.values())),
        'requested_snapshot':cutoff,'selected_prior_snapshot_date':source_date,'member_count':len(target),
        'interval_table_comparison':{'inclusive_missing':sorted(target-inclusive),'inclusive_extra':sorted(inclusive-target),
            'exclusive_missing':sorted(target-exclusive),'exclusive_extra':sorted(exclusive-target)},
        'historical_names_absent_from_current_table':sorted(target-current_symbols),
        'latest_history_vs_current_table':{'historical_only':sorted(set(parsed[max(dates)])-current_symbols),
            'current_only':sorted(current_symbols-set(parsed[max(dates)]))},
        'security_identifiers_in_historical_table':False,'announcement_or_availability_times_in_historical_table':False,
        'index_owner_authentication':False,'membership_admitted':False,'strategy_registered':False,
        'prices_or_strategy_returns_loaded':False,'orders_enabled':False,
        'source_limits':['Community reconstruction, not index-provider-certified historical membership.',
            'Ticker symbols alone do not establish continuous security identity or execute ticker-change sales.',
            'Current CIKs and sectors cannot be blindly backdated to all historical tickers.',
            'Original 1996-2019 data attributed by repository author to Trading Evolved; early coverage gaps acknowledged.',
            'Repository MIT license recorded, underlying source-data rights not separately certified.',
            'Delisted prices, corporate actions, share classes and historical fundamental disclosures still require coverage audit.'],
        'capture_sha256':hashlib.sha256((HERE/'capture.json').read_bytes()).hexdigest(),
        'audit_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    for filename,data in [('structure_audit.json',result),('candidate_membership_20221230.json',
        {'status':'UNVERIFIED_SOURCE_SNAPSHOT_NOT_A_STRATEGY_UNIVERSE','requested_date':cutoff,'source_date':source_date,
         'source_commit':capture['commit'],'source_file':name,'symbols':sorted(target)})]:
        with (HERE/filename).open('x') as f: json.dump(data,f,indent=2);f.write('\n')
    print(json.dumps({k:result[k] for k in ['source_rows','first_source_date','last_source_date','member_count','selected_prior_snapshot_date','duplicate_dates','interval_table_comparison']}))


if __name__=='__main__':main()
