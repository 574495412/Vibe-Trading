"""Local offline NLI extension with fixed pre-window weights and input semantics.

SentencePiece input matches the original Transformers 4.19 slow tokenizer for
ordinary text under the pinned settings. Embedded model special tokens are
rejected rather than silently changing the input. Optional ML imports are lazy.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

REVISION = '9086d78af18a62546cf05a768934d291684d6309'
MODEL = 'MoritzLaurer/mDeBERTa-v3-base-mnli-xnli'
WEIGHTS_SHA = '65af59b1ff4450b09ecbf13ca35c840dbf038b26ff8e10e5ea89ca724828ed1e'
SPM_SHA = '13c8d666d62a7bc4ac8f040aab68e942c861f93303156cc28f5c7e885d86d6e3'
HYPOTHESES = (
    ('hawkish', 'The central bank is tightening monetary policy.'),
    ('dovish', 'The central bank is easing monetary policy.'),
    ('neutral', 'The central bank is keeping monetary policy unchanged.'),
)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def token_digest(ids):
    return hashlib.sha256(json.dumps(ids, separators=(',', ':')).encode()).hexdigest()


def entailment_scores(logits):
    """Three candidate hypotheses; NLI class zero is entailment."""
    if len(logits) != 3 or any(len(row) != 3 for row in logits):
        raise ValueError('Three hypotheses by three NLI classes required')
    if not all(math.isfinite(x) for row in logits for x in row):
        raise ValueError('Finite logits required')
    maximum = max(row[0] for row in logits)
    terms = [math.exp(row[0] - maximum) for row in logits]
    total = math.fsum(terms)
    return [v / total for v in terms]


def aggregate_blocks(blocks):
    if not blocks:
        raise ValueError('Nonempty premise required')
    end = 0
    for block in blocks:
        if block['start'] != end or not end < block['end'] <= end + 192:
            raise ValueError('Contiguous nonempty blocks required')
        end = block['end']
        if len(block['scores']) != 3 or any(not math.isfinite(s) or s < 0 for s in block['scores']) or abs(math.fsum(block['scores'])-1) > 1e-10:
            raise ValueError('Normalized candidate probabilities required')
    scores = [math.fsum((b['end']-b['start'])*b['scores'][j] for b in blocks)/end for j in range(3)]
    return dict(stance=HYPOTHESES[max(range(3), key=scores.__getitem__)][0],
                scores=dict(zip((h[0] for h in HYPOTHESES), scores)), tokens=end)


class LegacySentencePiece:
    def __init__(self, directory):
        import sentencepiece
        directory = Path(directory)
        settings = json.loads((directory/'tokenizer_config.json').read_text())
        if settings['do_lower_case'] or settings['split_by_punct'] or settings['sp_model_kwargs']:
            raise ValueError('Exact pinned slow tokenizer settings required')
        self.spm = sentencepiece.SentencePieceProcessor(model_file=str(directory/'spm.model'))
        if self.spm.get_piece_size() != 250101:
            raise ValueError('Pinned SentencePiece vocabulary required')
        self.special = {'[PAD]': 0, '[CLS]': 1, '[SEP]': 2, '[UNK]': 3}
        if any(self.spm.id_to_piece(i) != s for s, i in self.special.items()):
            raise ValueError('Special token IDs mismatch')
        if json.loads((directory/'added_tokens.json').read_text()) != {'[MASK]': 250101}:
            raise ValueError('Pinned added token required')
        self.version = sentencepiece.__version__

    def encode(self, text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Nonempty text required')
        if any(s in text for s in (*self.special, '[MASK]')):
            raise ValueError('Embedded model special token unsupported')
        # Original SPMTokenizer._encode_as_pieces, followed by PieceToId.
        pieces = self.spm.encode(text, out_type=str)
        ids = [self.spm.piece_to_id(p) for p in pieces]
        if not ids:
            raise ValueError('Empty token sequence')
        return ids

    @staticmethod
    def pair(premise, hypothesis):
        result = [1] + premise + [2] + hypothesis + [2]
        if len(result) > 256 or not premise or not hypothesis:
            raise ValueError('Pair exceeds frozen full-input contract')
        return result


class FrozenPolicyNLI:
    def __init__(self, directory):
        directory = Path(directory)
        receipt = json.loads((directory/'COMPLETE.json').read_text())
        names = {'README.md','config.json','special_tokens_map.json','tokenizer_config.json',
                 'added_tokens.json','spm.model','model.safetensors'}
        files = receipt['files']
        if receipt['revision'] != REVISION or receipt['model'] != MODEL or len(files) != 7 or {r['name'] for r in files} != names:
            raise ValueError('Exact pinned model required')
        for r in files:
            path = directory/r['name']
            if path.stat().st_size != r['bytes'] or digest(path) != r['sha256'] or r['url'] != f'https://huggingface.co/{MODEL}/resolve/{REVISION}/{r["name"]}':
                raise ValueError('Pinned model identity mismatch')
        if digest(directory/'model.safetensors') != WEIGHTS_SHA or digest(directory/'spm.model') != SPM_SHA:
            raise ValueError('Pinned weights/tokenizer mismatch')
        config = json.loads((directory/'config.json').read_text())
        if config['id2label'] != {'0':'entailment','1':'neutral','2':'contradiction'} or config['architectures'] != ['DebertaV2ForSequenceClassification']:
            raise ValueError('Pinned label mapping/architecture required')
        import torch
        import transformers
        from safetensors.torch import load_file
        from transformers import DebertaV2Config, DebertaV2ForSequenceClassification
        torch.set_num_threads(2)
        torch.use_deterministic_algorithms(True)
        torch.manual_seed(0)
        configuration = DebertaV2Config.from_json_file(str(directory/'config.json'))
        configuration._attn_implementation = 'eager'
        self.model = DebertaV2ForSequenceClassification(configuration).to(device='cpu', dtype=torch.float32)
        state = load_file(str(directory/'model.safetensors'), device='cpu')
        removed_buffers = []
        # Original transformers persisted a deterministic nonparameter buffer;
        # modern transformers regenerates it. Verify every integer first.
        key = 'deberta.embeddings.position_ids'
        if key in state and key not in self.model.state_dict():
            value = state.pop(key)
            expected = torch.arange(configuration.max_position_embeddings).reshape(1, -1)
            if value.dtype != torch.int64 or not torch.equal(value, expected):
                raise ValueError('Unexpected legacy position buffer')
            removed_buffers.append(key)
        self.model.load_state_dict(state, strict=True)
        self.model.eval()
        self.tokenizer = LegacySentencePiece(directory)
        self.hypotheses = [self.tokenizer.encode(text) for _, text in HYPOTHESES]
        self.torch = torch
        self.identity = dict(model=MODEL,revision=REVISION,weights_sha256=WEIGHTS_SHA,
            spm_sha256=SPM_SHA,torch=torch.__version__,transformers=transformers.__version__,
            sentencepiece=self.tokenizer.version,device='cpu',dtype='float32',threads=2,
            attention='eager',batch_size=8,premise_block=192,pair_max=256,
            tokenizer='local source-faithful restricted slow SentencePiece adapter',
            source_vocabulary=250101,added_mask_id=250101,model_embedding_rows=configuration.vocab_size,
            removed_verified_nonparameter_buffers=removed_buffers)

    def score(self, text):
        ids = self.tokenizer.encode(text)
        blocks, pairs = [], []
        for start in range(0, len(ids), 192):
            chunk = ids[start:start+192]
            blocks.append(dict(start=start,end=start+len(chunk),tokens_sha256=token_digest(chunk)))
            pairs.extend(self.tokenizer.pair(chunk, h) for h in self.hypotheses)
        logits = []
        with self.torch.inference_mode():
            for start in range(0, len(pairs), 8):
                batch = pairs[start:start+8]
                width = max(map(len,batch))
                inputs = self.torch.tensor([p+[0]*(width-len(p)) for p in batch])
                masks = self.torch.tensor([[1]*len(p)+[0]*(width-len(p)) for p in batch])
                logits.extend(self.model(input_ids=inputs, attention_mask=masks).logits.tolist())
        for i, block in enumerate(blocks):
            block['logits'] = logits[i*3:i*3+3]
            block['scores'] = entailment_scores(block['logits'])
        return dict(**aggregate_blocks(blocks),blocks=blocks,tokens_sha256=token_digest(ids),
                    text_sha256=hashlib.sha256(text.encode()).hexdigest(),model_identity=self.identity)
