"""Local extension: offline, pinned financial text classification, not returns.

Optional torch/transformers imports stay lazy; the normal account engine does
not require the research NLP environment. No provider calls or remote code.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


REVISION = '54bddcea2cca580dd1df6a88d33242dcf4c61a71'
WEIGHTS_SHA256 = 'e15a7b5738df7f17553399b6d94c6e2ff69c89245d066e8e5d183f5803a554e3'
LABELS = {'0': 'positive', '1': 'negative', '2': 'neutral'}


def file_sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate_model_inputs(directory: str | Path) -> dict:
    directory = Path(directory)
    receipt = json.loads((directory / 'COMPLETE.json').read_text())
    names = {'config.json', 'vocab.txt', 'tokenizer_config.json', 'special_tokens_map.json',
             'README.md', 'pytorch_model.bin'}
    files = receipt['files']
    if len(files) != len(names) or {f['name'] for f in files} != names:
        raise ValueError('Exact pinned input file set required')
    for record in files:
        path = directory / record['name']
        if path.stat().st_size != record['bytes'] or file_sha(path) != record['sha256']:
            raise ValueError('Model input identity mismatch')
        if record['url'] != f'https://huggingface.co/ProsusAI/finbert/resolve/{REVISION}/{record["name"]}':
            raise ValueError('Pinned model revision required')
    if next(f for f in files if f['name'] == 'pytorch_model.bin')['sha256'] != WEIGHTS_SHA256:
        raise ValueError('Pinned weight hash mismatch')
    config = json.loads((directory / 'config.json').read_text())
    if config['id2label'] != LABELS or config['architectures'] != ['BertForSequenceClassification']:
        raise ValueError('Pinned architecture/label mapping required')
    return receipt


class FrozenFinBert:
    """Fixed CPU FP32, deterministic document-independent inference."""

    def __init__(self, directory: str | Path):
        directory = Path(directory)
        self.receipt = validate_model_inputs(directory)
        import torch
        import transformers
        from transformers import BertConfig, BertForSequenceClassification, BertTokenizer

        torch.set_num_threads(2)
        torch.use_deterministic_algorithms(True)
        torch.manual_seed(0)
        configuration = BertConfig.from_json_file(str(directory / 'config.json'))
        configuration._attn_implementation = 'eager'
        model = BertForSequenceClassification(configuration).to(device='cpu', dtype=torch.float32)
        # Never unpickle arbitrary code; pinned legacy weights are tensor-only.
        state = torch.load(directory / 'pytorch_model.bin', map_location='cpu', weights_only=True)
        if not isinstance(state, dict) or not all(isinstance(v, torch.Tensor) for v in state.values()):
            raise ValueError('Tensor-only state dictionary required')
        removed_buffers = []
        # Older transformers persisted this deterministic integer buffer. It is
        # not a trainable parameter; verify it exactly before dropping the key
        # that modern BERT generates internally as a nonpersistent buffer.
        if 'bert.embeddings.position_ids' in state and 'bert.embeddings.position_ids' not in model.state_dict():
            ids = state.pop('bert.embeddings.position_ids')
            if ids.dtype != torch.int64 or not torch.equal(ids, torch.arange(configuration.max_position_embeddings).reshape(1, -1)):
                raise ValueError('Unexpected legacy position buffer')
            removed_buffers.append('bert.embeddings.position_ids')
        model.load_state_dict(state, strict=True)
        model.eval()
        settings = json.loads((directory / 'tokenizer_config.json').read_text())
        settings.pop('name_or_path', None)
        self.tokenizer = BertTokenizer(vocab=str(directory / 'vocab.txt'), **settings)
        if self.tokenizer.vocab_size != configuration.vocab_size:
            raise ValueError('Tokenizer/model vocabulary mismatch')
        self.model = model
        self.torch = torch
        self.identity = dict(model='ProsusAI/finbert', revision=REVISION, weights_sha256=WEIGHTS_SHA256,
                             labels=LABELS, torch=torch.__version__, transformers=transformers.__version__,
                             device='cpu', dtype='float32', threads=2, batch_size=16, max_tokens=256,
                             attention='eager', removed_verified_nonparameter_buffers=removed_buffers,
                             classification_is_expected_stock_return=False)

    def score_document(self, sentences: list[str]) -> dict:
        if not isinstance(sentences, list) or not 1 <= len(sentences) <= 64 or not all(isinstance(s, str) and s.strip() for s in sentences):
            raise ValueError('One nonempty document of at most64 sentences required')
        probabilities = []
        with self.torch.inference_mode():
            for start in range(0, len(sentences), 16):
                inputs = self.tokenizer(sentences[start:start+16], return_tensors='pt', padding=True,
                                        truncation=True, max_length=256)
                logits = self.model(**inputs).logits
                probabilities.extend(self.torch.softmax(logits, dim=-1).tolist())
        if not all(len(p) == 3 and all(0 <= x <= 1 for x in p) and abs(sum(p)-1) < 1e-5 for p in probabilities):
            raise ValueError('Invalid classifier probabilities')
        return dict(score=sum(p[0]-p[1] for p in probabilities)/len(probabilities),
                    sentence_probabilities=probabilities, sentences=len(sentences),
                    score_definition='equalmean(Ppositive-Pnegative)', model_identity=self.identity)
