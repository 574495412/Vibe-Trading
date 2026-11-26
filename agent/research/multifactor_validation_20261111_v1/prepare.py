"""Admit archived ETF quotes/dividends under the reference account contract."""
from copy import deepcopy
from pathlib import Path
import subprocess
import pandas as pd
import yaml
from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / 'runtime/inputs_v3'
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / 'protocol.json')
    save(out / 'protocol.json', protocol)
    reference_root = HERE.parent / 'acceleration_filing_revalidation_20261111_v1'
    reference = read(reference_root / 'runtime/inputs_v1/prepared.json')['markets']['US']
    reference_cfg = read(reference['base_config'])
    assert sha(reference['base_config']) == reference['base_config_sha256']
    hashes = {reference['base_config']: sha(reference['base_config']), str(reference_root / 'results.json'): sha(reference_root / 'results.json')}
    source_root = HERE.parent / 'conservative_native_20261106_v1/runtime/main_v1'
    sources = read(source_root / 'accounts.json')
    configs, raw, events, source_runs = {}, {}, {}, {}
    for policy, name in [('QQQ','QQQ'),('MTUM','MTUM'),('QUAL_MTUM','INCUMBENT')]:
        (row,) = [r for r in sources if r['name'] == name and r['cost'] == 'standard' and r['claim'] == 'gross' and r['status'] == 'ok']
        run = Path(row['run_dir'])
        prov = read(run / 'research_provenance.json')
        for filename, key in [('config.json','config_sha256'),('data_bridge.yaml','bridge_sha256')]:
            assert sha(run / filename) == prov[key]
            hashes[str(run / filename)] = sha(run / filename)
        cfg = read(run / 'config.json')
        # GlobalEquityEngine's effective default leverage is 1.0; older ETF
        # configs omit it while the reference explicitly writes one.
        assert cfg.get('leverage', 1.) == reference_cfg.get('leverage', 1.) == 1.
        exempt = {'codes','artifact_id','bench_type','us_corporate_actions','leverage'}
        assert all(cfg.get(k) == reference_cfg.get(k) for k in set(cfg) | set(reference_cfg) if k not in exempt), policy
        configs[policy], source_runs[policy] = cfg, str(run)
        for source in yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources']:
            path = source['path']
            assert sha(path) == prov['bridge_input_hashes'][path]
            hashes[path] = sha(path)
            frame = pd.read_csv(path, index_col=0, parse_dates=True)[['open','high','low','close','volume']]
            symbol = source['symbol']
            if symbol in raw:
                pd.testing.assert_frame_equal(raw[symbol], frame)
            raw[symbol] = frame
        for event in cfg['us_corporate_actions']:
            if event['symbol'] in {'QQQ.US','QUAL.US','MTUM.US'}:
                key = (event['symbol'],event['date'],event['kind'])
                assert key not in events or events[key] == event
                events[key] = event
    cfg = deepcopy(reference_cfg)
    cfg['codes'] = sorted(raw)
    cfg['us_corporate_actions'] = list(events.values())
    calendar = reference['calendars']['monthly']
    assert cfg['start_date'] <= calendar['decisions'][0] < cfg['evaluation_start_date'] == calendar['executions'][0]
    folder = out / 'US'
    folder.mkdir()
    bridge_sources = []
    for symbol, frame in raw.items():
        assert pd.Timestamp(calendar['decisions'][0]) in frame.index
        frame = frame.copy()
        frame['decision_monthly'] = frame.index.isin(pd.to_datetime(calendar['decisions'])).astype(int)
        path = folder / 'inputs' / (symbol + '.csv')
        path.parent.mkdir(exist_ok=True)
        frame.to_csv(path, index_label='date')
        bridge_sources.append({'symbol':symbol,'type':'csv','path':str(path),'columns':{'decision_monthly':'decision_monthly'}})
    bridge = folder / 'data_bridge.yaml'
    bridge.write_text(yaml.safe_dump({'sources':bridge_sources}))
    save(folder / 'base_config.json', cfg)
    fields = {'bridge':str(bridge),'bridge_sha256':sha(bridge),'base_config':str(folder/'base_config.json'),'base_config_sha256':sha(folder/'base_config.json'),
              'input_hashes':{s['path']:sha(s['path']) for s in bridge_sources},'calendars':{'monthly':calendar}}
    owners = [Path(__file__), HERE/'common.py',HERE/'protocol.json',HERE/'signal_engine.py',ROOT/'agent/backtest/validation.py',ROOT/'agent/backtest/paired_validation.py']
    hashes.update({str(p):sha(p) for p in owners})
    save(out/'prepared.json',{'protocol_sha256':sha(HERE/'protocol.json'),'source_and_input_hashes':hashes,'markets':{'US':fields},
        'source_runs':source_runs,'git_head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()})
    save(HERE/'prepared_summary.json',{'source_runs':source_runs,'all_reference_financial_settings_match':True,'symbols':sorted(raw),
         'native_dividend_events':len(events),'observations':{s:len(f) for s,f in raw.items()},'first_decision':calendar['decisions'][0],
         'evaluation_start':cfg['evaluation_start_date'],'monthly_executions':len(calendar['executions'])})
    print('PREPARED', sorted(raw), len(events), 'events; same reference contract', flush=True)


if __name__=='__main__':main()
