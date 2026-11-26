"""Freeze a resource-only continuation and retain exact prior owner versions."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(body):
    return hashlib.sha256(body).hexdigest()


def save(path, data):
    with path.open('x') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')


def main():
    p = HERE
    pilot = p.parent / 'factset_cpi_consensus_native_20261116_v1'
    arch = p / 'prior_owner_sources'
    arch.mkdir(exist_ok=True)
    assert not list(arch.iterdir())
    macro_path = p.parents[1] / 'backtest/loaders/macro_surprises.py'
    parser_path = p.parents[1] / 'backtest/loaders/factset_cpi_preview.py'
    macro = macro_path.read_text().split('\n\ndef monthly_macro_surprise_states', 1)[0].rstrip() + '\n'
    expected = json.loads((p / 'protocol.json').read_text())['files'][str(macro_path)]
    assert digest(macro.encode()) == expected
    (arch / 'macro_surprises.py').write_text(macro)
    s = parser_path.read_text()
    s = s.replace("*, latency_hours=1,\n                              source_layout='original'):", "*, latency_hours=1):")
    s = s.replace("    if source_layout not in {'original', 'publisher_variants_v1'}:\n        raise ValueError('Explicit supported publisher layout required')\n", '')
    a = s.index('    titles = {expected_title}')
    b = s.index("        raise ValueError('Forecast reference period/headline mismatch')", a)
    s = s[:a] + "    if title != expected_title or period.end_time.date() >= day:\n" + s[b:]
    a = s.index('    paths = {expected_path}')
    b = s.index("        raise ValueError('Exact source path and finite forecast values required')", a)
    s = s[:a] + "    if url.path != expected_path or not np.isfinite([float(headline[0][1]), float(core[0])]).all():\n" + s[b:]
    a = s.index('    release_statements = [release_statement]')
    b = s.index("        raise ValueError('Explicit next-day original BLS release identity required')", a)
    s = s[:a] + "    if text.count(release_statement) != 1:\n" + s[b:]
    expected = json.loads((pilot / 'implementation_freeze.json').read_text())['files'][str(parser_path)]
    assert digest(s.encode()) == expected
    (arch / 'factset_cpi_preview.py').write_text(s)
    save(p / 'prior_owner_custody.json', dict(at=datetime.now(timezone.utc).isoformat(),
        purpose='Exact pre-extension native bytes match previous frozen SHA. Prior experimental outputs unchanged.',
        files={str(x): digest(x.read_bytes()) for x in arch.iterdir()}))
    files = [p / 'capture_previews.py', p / 'previews.log', *sorted((p / 'catalog').glob('preview_*.index.json'))]
    save(p / 'storage_only_continuation_v3.json', dict(at=datetime.now(timezone.utc).isoformat(),
        old_capture_process_exit=1, old_complete_indexes=14,
        old_failure='Frozen1GiBfloor reached before next URL request. No complete-capture claim.',
        new_storage_contract=dict(minimum_free_bytes=314572800, maximum_additional_source_bytes=33554432),
        rationale='Remaining16previews*2MiBcap<=32MiB versus >1GBfree. No deletion,retry,native forecast/economic rule,gate or account change.',
        original_failure_preserved={str(x): digest(x.read_bytes()) for x in files}))
    s = (p / 'capture_catalog.py').read_text().replace("protocol['minimum_disk_bytes']", "json.loads((HERE / 'storage_only_continuation_v3.json').read_text())['new_storage_contract']['minimum_free_bytes']")
    with (p / 'capture_catalog_v3.py').open('x') as stream:
        stream.write(s)
    s = (p / 'capture_previews.py').read_text().replace('from capture_catalog import', 'from capture_catalog_v3 import')
    s = s.replace("if path.endswith('factset_cpi_preview.py'):", "if path.endswith(('factset_cpi_preview.py', 'macro_surprises.py')):")
    s = s.replace("    for entry in sorted(entries, key=lambda r: (r['reference_period'], r['source_url'])):\n", """    for entry in sorted(entries, key=lambda r: (r['reference_period'], r['source_url'])):
        existing = HERE / 'catalog' / ('preview_' + entry['reference_period'] + '.index.json')
        if existing.exists():
            row = json.loads(existing.read_text())
            assert row['source_url'] == entry['source_url']
            assert hashlib.sha256(Path(row['receipt']['path']).read_bytes()).hexdigest() == row['receipt']['sha256']
            receipts.append(row)
            continue
""")
    with (p / 'capture_previews_v3.py').open('x') as stream:
        stream.write(s)
    save(p / 'storage_resume_code_freeze.json', dict(at=datetime.now(timezone.utc).isoformat(),
        files={str(f): digest(f.read_bytes()) for f in [p / 'capture_catalog_v3.py', p / 'capture_previews_v3.py', p / 'storage_only_continuation_v3.json']}))


if __name__ == '__main__':
    main()
