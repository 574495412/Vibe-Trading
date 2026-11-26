"""Stage evidenced actions only, preserving every quote, score and strategy rule."""
import argparse
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals
from common import HERE,BASE,read,save,sha

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--old',required=True);parser.add_argument('--new',required=True);parser.add_argument('--events',required=True);args=parser.parse_args()
    old=BASE/'runtime'/args.old;new=BASE/'runtime'/args.new;assert not new.exists();events_path=HERE/args.events;pack=read(events_path);events=pack['events'];assert len({(e['symbol'],e['date']) for e in events})==len(events)
    meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);changes=[];cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-02-01')
    hashes={str(events_path):sha(events_path),str(Path(__file__)):sha(__file__),str(HERE/'common.py'):sha(HERE/'common.py')}
    for p,h in pack.get('supporting_hashes',{}).items():assert sha(p)==h;hashes[p]=h
    for event in events:
        assert event['kind'] in {'dividend','split','distribution'} and event.get('availability_model')
        assert sha(event['source_file'])==event['source_sha256'];hashes[event['source_file']]=event['source_sha256']
        clock=pd.Timestamp(event['known_at_model']);assert clock.tzinfo and clock<cal.session_open(event['date'])
        key=event['symbol'],event['date'];before=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])==key];assert len(before)==1
        cfg['us_corporate_actions']=[e for e in cfg['us_corporate_actions'] if (e['symbol'],e['date'])!=key]+[event];changes.append(dict(before=before,after=event))
    meta['source_and_input_hashes'].update(hashes);config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config));save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));save(new/'input_amendment.json',dict(changes=changes,source_prepared_sha256=sha(old/'prepared.json'),quotes_scores_calendar_universe_costs_unchanged=True));print('AMENDED',len(events),args.new,flush=True)

if __name__=='__main__':main()
