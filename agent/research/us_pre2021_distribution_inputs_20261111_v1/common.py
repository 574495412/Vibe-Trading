from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parent
ROOT = HERE.parents[2]
PRIOR = STUDIES / "us_pre2021_return_panel_20261111_v1"


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def freeze(path, data):
    if Path(path).exists():
        assert read(path) == data, f"Frozen content changed: {path}"
    else:
        save(path, data)
