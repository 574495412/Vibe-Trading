"""Native restricted reader/inference for one pinned historical chart classifier.

The downloaded Python implementation is never imported. A metadata-only class
admits its serialized module identity; forward evaluation is owned here and
uses only audited standard PyTorch layers. No portfolio or return calculation.
"""
import hashlib
from pathlib import Path

import numpy as np

CHECKPOINT_SHA256 = "4b8ac490a1e5921fae8cd62772c893c78a08b5751ff6dc47a27f45d57d1bd4a0"
SOURCE_COMMIT = "415e2acf2a5013afca67e383acd3edc61fced840"
CHECKPOINT_BYTES = 2853500
FIXED_BATCH_SIZE = 16


def validate_images(images):
    values = np.asarray(images)
    if values.dtype != np.uint8 or values.ndim != 3 or values.shape[1:] != (64, 60):
        raise ValueError("Exact uint8 Nx64x60 image contract required")
    if not 1 <= len(values) <= FIXED_BATCH_SIZE:
        raise ValueError("One through16images per fixed padded batch required")
    if not np.isin(values, [0, 255]).all():
        raise ValueError("Binary black0/white255 pixels required;no normalization")
    return values


class FrozenChartClassifier:
    """CPU-only frozen parameters with explicit module/hook/state contracts."""
    def __init__(self, checkpoint):
        path = Path(checkpoint)
        if path.stat().st_size != CHECKPOINT_BYTES or hashlib.sha256(path.read_bytes()).hexdigest() != CHECKPOINT_SHA256:
            raise ValueError("Exact source-pinned chart checkpoint required")
        import torch
        from torch import nn

        class MetadataOnlyNet(nn.Module):
            def forward(self, *args, **kwargs):
                raise RuntimeError("Downloaded model forward is never executed")

        allowed = [nn.Sequential, nn.Conv2d, nn.BatchNorm2d, nn.LeakyReLU,
                   nn.MaxPool2d, nn.Dropout, nn.Linear, nn.Softmax, nn.DataParallel,
                   set, (MetadataOnlyNet, "models.baseline.Net")]
        with torch.serialization.safe_globals(allowed):
            loaded = torch.load(path, map_location="cpu", weights_only=True)
        if type(loaded) is not nn.DataParallel or type(loaded.module) is not MetadataOnlyNet:
            raise ValueError("Exact audited checkpoint wrapper/module identities required")
        model = loaded.module
        expected_children = {"layer1", "layer2", "layer3", "fc1", "softmax"}
        if set(dict(model.named_children())) != expected_children:
            raise ValueError("Unexpected source model topology")
        module_types = {MetadataOnlyNet, nn.Sequential, nn.Conv2d, nn.BatchNorm2d,
                        nn.LeakyReLU, nn.MaxPool2d, nn.Dropout, nn.Linear, nn.Softmax}
        for name, module in model.named_modules():
            if type(module) not in module_types:
                raise ValueError("Unapproved standard layer: " + name)
            for field in ("_forward_hooks", "_forward_pre_hooks", "_backward_hooks", "_backward_pre_hooks"):
                if getattr(module, field, {}):
                    raise ValueError("Source callbacks are not an inference input")
        for name, inputs, outputs in [("layer1", 1, 64), ("layer2", 64, 128), ("layer3", 128, 256)]:
            layers = getattr(model, name)
            if [type(x) for x in layers] != [nn.Conv2d, nn.BatchNorm2d, nn.LeakyReLU, nn.MaxPool2d]:
                raise ValueError("Exact source block contract required")
            conv, norm, activation, pool = layers
            if ((conv.in_channels, conv.out_channels, conv.kernel_size, conv.stride, conv.padding, conv.dilation, conv.groups)
                    != (inputs, outputs, (5, 3), (3, 1), (12, 1), (2, 1), 1)
                    or norm.num_features != outputs or norm.eps != 1e-5
                    or activation.negative_slope != .01 or pool.kernel_size != (2, 1) or pool.stride != (2, 1)):
                raise ValueError("Source layer numerical configuration changed")
        if ([type(x) for x in model.fc1] != [nn.Dropout, nn.Linear]
                or model.fc1[0].p != .5 or model.fc1[1].in_features != 46080
                or model.fc1[1].out_features != 2 or model.softmax.dim != 1):
            raise ValueError("Exact two-class readout contract required")
        for name, tensor in model.state_dict().items():
            if tensor.device.type != "cpu" or not torch.isfinite(tensor).all():
                raise ValueError("Finite CPU-only source tensors required")
            if name.endswith("running_var") and (tensor < 0).any():
                raise ValueError("Nonnegative batch-normalization variance required")
        if any(p.dtype != torch.float32 for p in model.parameters()):
            raise ValueError("Source model parameters must remain float32")
        torch.set_num_threads(2)
        torch.use_deterministic_algorithms(True)
        model.eval()
        self._model, self._torch = model, torch
        self.identity = dict(source_repo="lich99/Stock_CNN", source_commit=SOURCE_COMMIT,
            checkpoint_sha256=CHECKPOINT_SHA256, checkpoint_bytes=CHECKPOINT_BYTES,
            torch=torch.__version__, device="cpu", dtype="float32", threads=2,
            batch_size=FIXED_BATCH_SIZE, input_shape=[64, 60], pixel_values=[0, 255],
            source_code_imported=False, weights_only_reader=True,
            downloaded_forward_executed=False, positive_class=1,
            output_is_expected_stock_return=False, declared_train_years=[1993, 2000],
            actual_training_receipt_verified=False, license_scope_verified=False,
            total_parameters=sum(p.numel() for p in model.parameters()))

    def predict(self, images):
        values = validate_images(images)
        padded = np.zeros((FIXED_BATCH_SIZE, 64, 60), dtype=np.uint8)
        padded[:len(values)] = values
        torch, model = self._torch, self._model
        with torch.inference_mode():
            x = torch.from_numpy(padded).to(dtype=torch.float32).reshape(FIXED_BATCH_SIZE, 1, 64, 60)
            for name in ("layer1", "layer2", "layer3"):
                x = getattr(model, name)(x)
            x = x.reshape(FIXED_BATCH_SIZE, 46080)
            logits = model.fc1(x)
            probabilities = torch.softmax(logits, dim=1).cpu().numpy()[:len(values)].copy()
        if (probabilities.shape != (len(values), 2) or not np.isfinite(probabilities).all()
                or (probabilities < 0).any() or (probabilities > 1).any()
                or not np.allclose(probabilities.sum(axis=1), 1, atol=1e-6, rtol=0)):
            raise ValueError("Finite two-class probabilities required")
        return probabilities
