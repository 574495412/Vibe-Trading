"""Resolve only the actually held NVDA split that blocked the native control."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone
from pypdf import PdfReader
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE,read,save,freeze,sha


def main():
    url='https://investor.nvidia.com/files/doc_downloads/doc_faq/06/21/NVIDIA-2021-Stock-Split-FAQ.pdf'
    out=HERE/'runtime/held_NVDA_split';out.mkdir(exist_ok=False)
    freeze(HERE/'held_split_plan.json',dict(symbol='NVDA.US',date='2021-07-20',ratio=4,
        reason='Actual pure-momentum holding failed native account at the split; cannot omit a fourfold share change',
        source=url,signals_and_costs_unchanged=True,only_one_action_amended=True))
    response=throttled_get(url,host_key='investor.nvidia.com',min_interval=1.,headers={'User-Agent':sec._user_agent()},timeout=30)
    path=out/'issuer_FAQ.pdf';path.write_bytes(response.content)
    receipt=dict(url=url,path=str(path),sha256=sha(path),status=response.status_code,captured_at_utc=datetime.now(timezone.utc).isoformat())
    save(out/'receipt.json',receipt);response.raise_for_status()
    text=' '.join(' '.join(p.extract_text().split()) for p in PdfReader(path).pages)
    (out/'issuer_FAQ.txt').write_text(text)
    assert all(t.lower() in text.lower() for t in ['four-for-one','July 20, 2021','three additional shares','Yes, stockholders approved'])
    source=HERE/'runtime/inputs_price_return';prep=read(source/'prepared.json');cfg=read(prep['markets']['US']['base_config'])
    before=[e for e in cfg['us_corporate_actions'] if e['symbol']=='NVDA.US' and e['date']=='2021-07-20']
    assert len(before)==1 and before[0]['kind']=='unsupported'
    after=dict(symbol='NVDA.US',date='2021-07-20',kind='split',ratio=4.,source=url,
        source_file=str(path),source_sha256=sha(path),source_is_retrospective_capture=True,
        historical_dissemination_certified=False)
    cfg['us_corporate_actions']=[after if e==before[0] else e for e in cfg['us_corporate_actions']]
    target=HERE/'runtime/inputs_price_return_split';target.mkdir(exist_ok=False)
    save(target/'base_config.json',cfg);save(target/'protocol.json',read(source/'protocol.json'))
    updated=deepcopy(prep);updated['markets']['US'].update(base_config=str(target/'base_config.json'),base_config_sha256=sha(target/'base_config.json'))
    for file in [HERE/'held_split_plan.json',path,out/'receipt.json',target/'protocol.json']:
        updated['source_and_input_hashes'][str(file)]=sha(file)
    save(target/'prepared.json',updated);save(target/'factor_receipts.json',read(source/'factor_receipts.json'))
    save(HERE/'held_split_change.json',dict(before=before[0],after=after,source_receipt=receipt,
        other46_events_unchanged=True,all_scores_and_price_inputs_unchanged=True,publication_clock_not_certified=True))
    print('HELD_NVDA_SPLIT_RESOLVED ratio4,2021Jul20;unchanged signals/quotes/46other events')


if __name__=='__main__':main()
