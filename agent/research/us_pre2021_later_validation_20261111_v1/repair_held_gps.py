"""Actual held GPS->GAP rename: existing data, same-share native lineage."""
from pathlib import Path
import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from common import HERE,STUDIES,read,save,freeze,sha


def main():
    original=read(HERE/'input_manifest.json');prior=next(r for r in original['quote_sources'] if r['symbol']=='GPS')
    notice=next(r for r in read(STUDIES/'us_pre2021_return_panel_20261111_v1/source_receipts.json') if r['name']=='GPS_GAP')
    assert notice['status']==200 and sha(notice['path'])==notice['sha256']
    text=Path(notice['text_path']).read_text();assert 'August 8, 2024' in text and 'August 22, 2024' in text
    freeze(HERE/'held_GPS_repair_plan.json',dict(reason='Actual held GPS missing2024Aug22 at documented ticker change; preserve original member',
        issuer_cik='0000039911',share_class='Common Stock, $0.05 par value',quantity_ratio=1,boundary='2024-08-22',
        prior=prior,notice=notice,source_policy='Frozen publisher GAP close/OHLC, no subsequent split metadata; no fitted rescaling and no fresh HTTP'))
    folder=HERE/'runtime/held_GPS_v1';folder.mkdir(exist_ok=False)
    raw=pd.read_parquet(original['raw_publisher_subset']);pub=raw[raw.ticker.eq('GAP')].set_index('date').sort_index()
    assert pub.loc['2024-08-22':].stock_splits.fillna(0).isin([0,1]).all()
    frame=pub.loc['2022-12-30':'2026-09-30',['open','high','low','close','volume']]
    child=folder/'GAP.csv';frame.to_csv(child,index_label='date')
    old=pd.read_csv(prior['path'],index_col=0,parse_dates=True,float_precision='round_trip')
    ratio=old.close/frame.close.reindex(old.index)
    assert float((ratio-1).abs().max())<1e-6
    base=dict(issuer_cik='0000039911',share_class='Common Stock, $0.05 par value',quote_currency='USD',quantity_ratio=1)
    segments=[dict(**base,provider_symbol='GPS.US',source_path=prior['path'],source_sha256=prior['sha256'],valid_from='2022-12-30',valid_to='2024-08-22'),
        dict(**base,provider_symbol='GAP.US',source_path=str(child),source_sha256=sha(child),valid_from='2024-08-22',valid_to='2026-10-01',
            notice_known_at='2024-08-09T00:59:59-04:00',effective_open='2024-08-22T09:30:00-04:00',notice_source=notice['url'])]
    sessions=xcals.get_calendar('XNYS').sessions_in_range('2022-12-30','2026-09-30')
    joined,receipt=compose_ticker_lineage('GPS.US',segments,sessions)
    np.testing.assert_allclose(joined.loc[:'2024-08-21'],old,rtol=0,atol=1e-12)
    path=folder/'GPS.csv';joined.to_csv(path,index_label='date')
    entries=yaml.safe_load(Path(original['bridge']).read_text())['sources']
    full_spy=HERE/'runtime/inputs_benchmark_complete/SPY.US.csv'
    updated=[{**r,'path':str(path)} if r['symbol']=='GPS.US' else {**r,'path':str(full_spy)} if r['symbol']=='SPY.US' else r for r in entries]
    bridge=folder/'bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=updated),sort_keys=False))
    manifest={**original,'bridge':str(bridge),'bridge_sha256':sha(bridge)}
    manifest['source_hashes']={**original['source_hashes'],notice['path']:notice['sha256'],str(child):sha(child),str(full_spy):sha(full_spy),
        str(HERE/'held_GPS_repair_plan.json'):sha(HERE/'held_GPS_repair_plan.json')}
    manifest['quote_sources']=[{**r,'path':str(path),'sha256':sha(path),'rows':len(joined),'last':'2026-09-30','source':'native_GPS_GAP_same_share_lineage'} if r['symbol']=='GPS' else r for r in original['quote_sources']]
    save(HERE/'input_manifest_v2.json',manifest)
    save(HERE/'held_GPS_review.json',dict(native_lineage=receipt,rows=len(joined),pre_rename_rows_unchanged=True,
        max_old_overlap_relative_difference=float((ratio-1).abs().max()),quantity_and_cash_actions_created=False,network_requests=0,
        original_member_retained=True,canonical_symbol='GPS.US',actual_provider_after_rename='GAP.US',production_eligible=False))
    print('HELD_GPS_REPAIRED sameCIK/class,ratio1;frozen inputs only;original505 members retained')


if __name__=='__main__':main()
