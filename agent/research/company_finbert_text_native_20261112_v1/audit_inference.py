"""Engineering validation only, no predictive-power or return claims."""
import json
from pathlib import Path
import time

from src.quantlib.frozen_finbert import FrozenFinBert, file_sha

ROOT = Path(__file__).resolve().parent


def main():
    model = FrozenFinBert(ROOT / 'runtime/model')
    manifest = json.loads((ROOT / 'capture_manifest.json').read_text())
    ready = []
    for event in manifest['events']:
        result_path = ROOT / 'runtime/corpus' / event['key'] / 'result.json'
        if result_path.exists():
            result = json.loads(result_path.read_text())
            if result['status'] == 'text_ready':
                ready.append(result)
        if len(ready) == 2:
            break
    if len(ready) != 2:
        raise ValueError('Need first two chronologically admitted real documents')
    documents = []
    for result in ready:
        path = Path(result['narrative_path'])
        if file_sha(path) != result['narrative_sha256']:
            raise ValueError('Narrative changed')
        documents.append(json.loads(path.read_text())['sentences'])
    start = time.monotonic()
    first = model.score_document(documents[0])
    model.score_document(documents[1])
    repeated = model.score_document(documents[0])
    assert first == repeated, 'Other/future document inference must not change a past score'
    # A second independently loaded identical model must produce exact outputs.
    independent = FrozenFinBert(ROOT / 'runtime/model').score_document(documents[0])
    assert first == independent, 'Reload must not change model outputs'
    output = dict(status='passed', engineering_only=True, first_document=ready[0]['event'],
                  second_document=ready[1]['event'], per_document_independence_exact=True,
                  independently_reloaded_model_exact=True, first_output=first,
                  seconds=time.monotonic()-start,
                  native_owner_sha256=file_sha(ROOT.parents[1] / 'src/quantlib/frozen_finbert.py'),
                  nlp_packages_sha256=file_sha(ROOT / 'runtime/nlp_packages.txt'),
                  model_manifest_sha256=file_sha(ROOT / 'runtime/model/COMPLETE.json'),
                  stock_predictive_power_validated=False, native_accounts=0)
    (ROOT / 'inference_audit.json').write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({k: v for k, v in output.items() if k != 'first_output'}), flush=True)


if __name__ == '__main__':
    main()
