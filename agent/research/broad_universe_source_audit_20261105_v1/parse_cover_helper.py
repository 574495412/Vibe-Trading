"""Bundled-lxml parsing subprocess for locally captured public annual filings."""
import importlib.util
from pathlib import Path
import json
import sys

path=Path(__file__).resolve().with_name('capture_covers.py')
spec=importlib.util.spec_from_file_location('frozen_cover_parser_v1',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
if __name__=='__main__':
    print(json.dumps(module.parse_cover(Path(sys.argv[1]).read_bytes())))
