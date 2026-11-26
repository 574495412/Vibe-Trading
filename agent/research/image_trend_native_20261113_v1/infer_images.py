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
    for start in range(0,len(images),FIXED_BATCH_SIZE):
        end=min(start+FIXED_BATCH_SIZE,len(images))
        probabilities[start:end]=model.predict(images[start:end])
        if start%1024==0:print('INFERRED',end,'OF',len(images),flush=True)
    output=root/'probabilities.npy'
    np.save(output,probabilities,allow_pickle=False)
    (root/'inference_receipt.json').write_text(json.dumps(dict(status='complete',
        completed_at=datetime.now(timezone.utc).isoformat(),images=len(images),model_identity=model.identity,
        probabilities_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        native_factor_analysis_calls=0,native_accounts=0),indent=2)+'\n')
    print('ALL_FROZEN_CHART_IMAGES_COMPLETE',len(images),flush=True)


if __name__=='__main__':main()
