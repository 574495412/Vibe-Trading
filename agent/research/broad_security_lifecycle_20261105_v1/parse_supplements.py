"""Normalize captured primary supplements without assigning event semantics."""
from datetime import datetime, timezone
import re
from lxml import html
from .parse_legal import HERE, read, save, sha


def run():
    folder = HERE / 'supplement_text'
    folder.mkdir(exist_ok=False)
    sources = read(HERE / 'supplement_capture.json')['sources']
    output = {}
    for name, receipt in sources.items():
        from pathlib import Path
        original = Path(receipt['file'])
        if receipt['http_status'] != 200 or sha(original) != receipt['sha256']:
            raise ValueError('Missing or altered original: ' + name)
        root = html.fromstring(original.read_bytes())
        for node in root.xpath('//script|//style'):
            node.drop_tree()
        normalized = re.sub(r'\s+', ' ', ' '.join(root.itertext())).strip()
        path = folder / (name + '.txt')
        with path.open('x') as f:
            f.write(normalized + '\n')
        output[name] = dict(receipt, text_file=str(path), text_sha256=sha(path))
    save(HERE / 'supplement_parsed.json', {
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'code_sha256': sha(__file__), 'sources': output, 'orders_enabled': False,
    })
    print({'primary_supplements_parsed': len(output)})


if __name__ == '__main__':
    run()
