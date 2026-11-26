"""Optional NLP code must reject invalid identities before model loading."""
import hashlib
import json

import pytest

from src.quantlib.frozen_finbert import REVISION, validate_model_inputs


def test_reject_receipt_only_fake_model_and_tampered_local_bytes(tmp_path):
    files = []
    for name in ('config.json', 'vocab.txt', 'tokenizer_config.json', 'special_tokens_map.json', 'README.md', 'pytorch_model.bin'):
        content = b'fake'
        (tmp_path / name).write_bytes(content)
        files.append(dict(name=name, bytes=4, sha256=hashlib.sha256(content).hexdigest(),
                          url=f'https://huggingface.co/ProsusAI/finbert/resolve/{REVISION}/{name}'))
    (tmp_path / 'COMPLETE.json').write_text(json.dumps(dict(files=files)))
    with pytest.raises(ValueError, match='Pinned weight hash'):
        validate_model_inputs(tmp_path)
    (tmp_path / 'config.json').write_bytes(b'evil')
    with pytest.raises(ValueError, match='identity mismatch'):
        validate_model_inputs(tmp_path)


def test_reject_unpinned_revision_before_loading_optional_libraries(tmp_path):
    names = ('config.json', 'vocab.txt', 'tokenizer_config.json', 'special_tokens_map.json', 'README.md', 'pytorch_model.bin')
    files = []
    for name in names:
        (tmp_path / name).write_bytes(b'')
        files.append(dict(name=name, bytes=0, sha256=hashlib.sha256(b'').hexdigest(),
                          url=f'https://huggingface.co/ProsusAI/finbert/resolve/main/{name}'))
    (tmp_path / 'COMPLETE.json').write_text(json.dumps(dict(files=files)))
    with pytest.raises(ValueError, match='revision'):
        validate_model_inputs(tmp_path)
