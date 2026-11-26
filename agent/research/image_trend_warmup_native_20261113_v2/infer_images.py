"""Frozen CPU inference in the existing immutable Torch environment, no pandas."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

from src.quantlib.frozen_chart_model import FrozenChartClassifier, FIXED_BATCH_SIZE

HERE=Path(__file__).resolve().parent


def main():
    protocol=json.loads((HERE/'validation_protocol.json').read_text())
    root=HERE/'runtime/inputs'
    images_path=root/'images.npy'
    receipt=json.loads((root/'image_manifest.json').read_text())
    assert hashlib.sha256(images_path.read_bytes()).hexdigest()==receipt['images_sha256']
    model=FrozenChartClassifier(protocol['source_checkpoint'])
    images=np.load(images_path,mmap_mode='r',allow_pickle=False)
    assert images.shape==(receipt['known_images'],64,60) and images.dtype==np.uint8
    probabilities=np.empty((len(images),2),dtype=np.float32)
    cache=json.loads((HERE/'cache_reuse_implementation.json').read_text());prior=Path(cache['parent_inputs'])
    assert hashlib.sha256((prior/'inference_receipt.json').read_bytes()).hexdigest()==cache['parent_inference_receipt_sha256']
    identity=json.loads((prior/'inference_receipt.json').read_text())['model_identity']
    assert identity==model.identity
    assert hashlib.sha256((prior/'probabilities.npy').read_bytes()).hexdigest()==cache['parent_probabilities_sha256']
    old=np.load(prior/'probabilities.npy',allow_pickle=False)
    indices=root/'reused_probability_indices.json'
    assert hashlib.sha256(indices.read_bytes()).hexdigest()==receipt['reused_indices_sha256']
    reused=json.loads(indices.read_text())
    known=set()
    for row in reused:
        assert row['new_index'] not in known
        probabilities[row['new_index']]=old[row['parent_index']];known.add(row['new_index'])
    pending=np.array([i for i in range(len(images)) if i not in known],dtype=int)
    for start in range(0,len(pending),FIXED_BATCH_SIZE):
        selected=pending[start:start+FIXED_BATCH_SIZE]
        probabilities[selected]=model.predict(images[selected])
        if start%256==0:print('NEW_INFERRED',min(start+FIXED_BATCH_SIZE,len(pending)),'OF',len(pending),flush=True)
    output=root/'probabilities.npy'
    np.save(output,probabilities,allow_pickle=False)
    (root/'inference_receipt.json').write_text(json.dumps(dict(status='complete',
        completed_at=datetime.now(timezone.utc).isoformat(),images=len(images),model_identity=model.identity,
        reused_exact_native_images=len(reused),newly_inferred_images=len(pending),
        probabilities_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        native_factor_analysis_calls=0,native_accounts=0),indent=2)+'\n')
    print('ALL_FROZEN_CHART_IMAGES_COMPLETE',len(images),flush=True)


if __name__=='__main__':main()
