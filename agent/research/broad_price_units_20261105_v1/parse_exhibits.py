"""Parse successful original exhibits, retaining the first failed responses."""
from datetime import datetime, timezone
from pathlib import Path
import re
from lxml import html
from .parse_filings import HERE, read, save, sha, normalize


def run():
    original = read(HERE / 'exhibit_capture_summary.json')['results']
    retries = {r['key']: r for r in read(HERE / 'exhibit_retry_summary.json')['results']}
    folder = HERE / 'exhibit_text'
    folder.mkdir(exist_ok=False)
    rows, unavailable = [], []
    for record in original:
        if record['status'] != 'CAPTURED' and retries.get(record['key'], {}).get('status') == 'CAPTURED':
            record = retries[record['key']]
        if sha(record['file']) != record['sha256']:
            raise ValueError('Exhibit changed')
        if record['status'] != 'CAPTURED':
            unavailable.append({'key': record['key'], 'url': record['url'], 'http_status': record['http_status']})
            continue
        root = html.fromstring(Path(record['file']).read_bytes())
        for node in root.xpath('//script|//style'):
            node.drop_tree()
        text = normalize(' '.join(root.itertext()))
        path = folder / (record['key'] + '.txt')
        with path.open('x') as f:
            f.write(text + '\n')
        matches = list(re.finditer(r'\bstock split\b|\breverse split\b|\bspin.off\b|\bstock dividend\b|\bshare distribution\b', text, re.I))
        rows.append({'key': record['key'], 'url': record['url'], 'file': record['file'],
            'source_sha256': record['sha256'], 'text_file': str(path), 'text_sha256': sha(path),
            'labels': record['labels'], 'event_keys': record['event_keys'], 'filing': record['filing'],
            'keyword_matches': [{'start': m.start(), 'end': m.end(), 'term': m.group()} for m in matches],
            'legal_semantics_not_automatically_verified': True})
    save(HERE / 'exhibits_parsed.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'exhibits': rows, 'unavailable': unavailable, 'code_sha256': sha(__file__), 'orders_enabled': False})
    print({'parsed_exhibits': len(rows), 'with_action_keywords': sum(bool(r['keyword_matches']) for r in rows),
        'unavailable': unavailable})


if __name__ == '__main__':
    run()
