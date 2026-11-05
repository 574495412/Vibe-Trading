"""Bundled parser entry for a captured document, without network activity."""
from pathlib import Path
import json
import sys
from link_covers import linked_securities

if __name__=='__main__':
    print(json.dumps(linked_securities(Path(sys.argv[1]).read_bytes())))
