import numpy as np
import pytest

from src.quantlib.frozen_chart_model import FrozenChartClassifier, validate_images


def test_exact_binary_image_and_fixed_batch_contract():
    images=np.zeros((2,64,60),dtype=np.uint8)
    images[0,:,1]=255
    assert validate_images(images) is images
    for bad in [images.astype(float),images[:,:63],images[0],np.zeros((17,64,60),dtype=np.uint8)]:
        with pytest.raises(ValueError):validate_images(bad)
    images[1,0,0]=1
    with pytest.raises(ValueError,match='Binary'):validate_images(images)


def test_checkpoint_identity_rejects_before_torch_import(tmp_path):
    path=tmp_path/'incorrect.pt';path.write_bytes(b'not a model')
    with pytest.raises(ValueError,match='source-pinned'):FrozenChartClassifier(path)
