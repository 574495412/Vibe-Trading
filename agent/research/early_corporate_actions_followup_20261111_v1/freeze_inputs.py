"""Freeze capture metadata before the complete original native cost matrix."""
from pathlib import Path
from common import HERE,BASE,read,save,sha

def main():
    old=BASE/'runtime/inputs_v12';new=BASE/'runtime/inputs_followup_frozen';assert not new.exists();meta=read(old/'prepared.json')
    paths=list(HERE.glob('*.py'))+list(HERE.glob('cash_amendments*.json'))+[HERE/'entitlement_amendments.json',HERE/'child_quote_receipt.json']+list((HERE/'runtime').glob('sources_v*/*.json'))
    for path in paths:meta['source_and_input_hashes'][str(path)]=sha(path)
    # Metadata-only freeze: identical allocation, inputs, events and diagnostics.
    save(new/'base_config.json',read(meta['markets']['US']['base_config']));meta['markets']['US'].update(base_config=str(new/'base_config.json'),base_config_sha256=sha(new/'base_config.json'))
    save(new/'prepared.json',meta)
    for name in ['protocol.json','factor_receipts.json']:save(new/name,read(old/name))
    save(new/'freeze_receipt.json',dict(parent_prepared_sha256=sha(old/'prepared.json'),financial_config_unchanged=True,source_metadata_pins=len(paths),new_hypothesis_or_parameter_search=False))
    print('FROZEN',len(paths),'metadata sources',flush=True)

if __name__=='__main__':main()
