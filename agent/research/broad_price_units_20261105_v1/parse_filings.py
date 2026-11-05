"""Normalize original filings and inventory bounded, same-accession exhibits."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import re
from lxml import html
import hashlib
import json

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    with Path(p).open('x') as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write('\n')


def normalize(text):
    return re.sub(r'\s+', ' ', text).strip()


def run():
    captures = read(HERE / 'filing_capture_summary.json')
    folder = HERE / 'filing_text'
    folder.mkdir(exist_ok=False)
    rows, exhibits = [], {}
    for original in captures['results']:
        path = Path(original['file'])
        if sha(path) != original['sha256'] or original['status'] != 'CAPTURED':
            raise ValueError('Original unavailable or changed')
        root = html.fromstring(path.read_bytes())
        for node in root.xpath('//script|//style'):
            node.drop_tree()
        text = normalize(' '.join(root.itertext()))
        text_path = folder / (original['key'] + '.txt')
        with text_path.open('x') as f:
            f.write(text + '\n')
        references = []
        own_dir = original['url'].rsplit('/', 1)[0] + '/'
        for anchor in root.xpath('//a[@href]'):
            href = anchor.get('href')
            url = urljoin(original['url'], href)
            if not url.startswith(own_dir) or urlsplit(url).query or urlsplit(url).fragment:
                continue
            if not urlsplit(url).path.lower().endswith(('.htm', '.html')):
                continue
            parent_rows = anchor.xpath('ancestor::tr[1]')
            row_text = normalize(' '.join(parent_rows[0].itertext())) if parent_rows else normalize(' '.join(anchor.itertext()))
            filename = urlsplit(url).path.rsplit('/', 1)[-1]
            match = re.match(r'^99\s*\.\s*\d', row_text) or re.search(r'(?:ex|exhibit)[-_]?99', filename, re.I)
            if not match or url == original['url']:
                continue
            key = original['key'] + '__' + filename
            exhibits[key] = {'key': key, 'url': url, 'parent_key': original['key'],
                'parent_source_sha256': original['sha256'], 'labels': original['labels'],
                'event_keys': original['event_keys'], 'filing': original['filing'], 'link_row_text': row_text}
            references.append(key)
        matches = list(re.finditer(r'\bstock split\b|\breverse split\b|\bspin.off\b|\bstock dividend\b|\bshare distribution\b', text, re.I))
        rows.append({'key': original['key'], 'url': original['url'], 'file': str(path),
            'source_sha256': original['sha256'], 'text_file': str(text_path), 'text_sha256': sha(text_path),
            'labels': original['labels'], 'event_keys': original['event_keys'], 'filing': original['filing'],
            'keyword_matches': [{'start': m.start(), 'end': m.end(), 'term': m.group()} for m in matches],
            'same_accession_exhibit_99_links': sorted(set(references)), 'legal_kind_inferred': False})
    save(HERE / 'filings_parsed.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'filings': rows, 'capture_summary_sha256': sha(HERE / 'filing_capture_summary.json'),
        'code_sha256': sha(__file__), 'orders_enabled': False})
    save(HERE / 'exhibit_capture_plan.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'jobs': exhibits, 'selection': 'Same accession HTML exhibits 99 linked by original filings; no external or incorporated-by-reference URLs.',
        'source_parsing_sha256': sha(HERE / 'filings_parsed.json'), 'orders_enabled': False})
    print({'originals_parsed': len(rows), 'with_action_keywords': sum(bool(r['keyword_matches']) for r in rows),
        'same_accession_exhibits': len(exhibits)})


if __name__ == '__main__':
    run()
