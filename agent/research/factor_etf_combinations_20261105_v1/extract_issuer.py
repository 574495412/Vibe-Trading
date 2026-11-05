"""Read-only issuer spreadsheet extraction using the bundled Python runtime."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import xml.etree.ElementTree as E
import zipfile

HERE = Path(__file__).resolve().parent
SS = 'urn:schemas-microsoft-com:office:spreadsheet'
OO = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'


def iso(value, fmt='%b %d, %Y'):
    return datetime.strptime(value.strip(), fmt).date().isoformat()


def extract_xml(path):
    raw = path.read_text()
    # Source has six unescaped ampersands in URL attributes. Escape only bare
    # ampersands in the parser input. Preserve original downloaded bytes.
    text, count = re.subn(r'&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)', '&amp;', raw)
    root = E.fromstring(text); sheets = {}
    for sheet in root.findall('{'+SS+'}Worksheet'):
        rows = []
        for row in sheet.findall('{'+SS+'}Table/{'+SS+'}Row'):
            cells = []
            for cell in row.findall('{'+SS+'}Cell'):
                idx = int(cell.get('{'+SS+'}Index', len(cells)+1))
                cells.extend([''] * (idx-len(cells)-1))
                d = cell.find('{'+SS+'}Data'); cells.append(d.text if d is not None and d.text else '')
            rows.append(cells)
        sheets[sheet.get('{'+SS+'}Name')] = rows
    return sheets, count


def extract_xlsx(path):
    with zipfile.ZipFile(path) as z:
        strings = [''.join(x.itertext()) for x in E.fromstring(z.read('xl/sharedStrings.xml'))]
        root = E.fromstring(z.read('xl/worksheets/sheet1.xml'))
    rows = []
    for row in root.findall('{'+OO+'}sheetData/{'+OO+'}row'):
        vals = {}
        for cell in row:
            v = cell.find('{'+OO+'}v'); text = v.text if v is not None else ''
            if cell.get('t') == 's': text = strings[int(text)]
            vals[re.sub(r'\d+', '', cell.get('r'))] = text
        rows.append(vals)
    return rows


def main():
    sources = {}; output = {}; diagnostics = {}
    for symbol in ['QUAL', 'MTUM', 'USMV', 'VLUE']:
        path = HERE/'capture'/f'{symbol}_issuer.xls'
        sheets, count = extract_xml(path)
        dividends = []
        for row in sheets['Distributions'][1:]:
            if not row: continue
            dividends.append({'ex_date': iso(row[1]), 'record_date': iso(row[0]), 'pay_date': iso(row[2]),
                              'amount': row[3], 'components': row[4:8]})
        nav = {iso(row[0]): row[1] for row in sheets['Historical'][1:] if row and row[0]}
        output[symbol] = {'dividends': dividends, 'issuer_nav': nav, 'fund_identity_rows': sheets['Holdings'][:5]}
        sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        diagnostics[symbol] = {'bare_ampersands_escaped_only_in_parser_input': count, 'distribution_rows': len(dividends), 'nav_rows': len(nav)}
    path = HERE/'capture_extra/SPY_issuer.xlsx'
    rows = [row for row in extract_xlsx(path) if row.get('B') == 'SPY']
    output['SPY'] = {'dividends': [{'ex_date': iso(r['D'], '%m/%d/%Y'), 'record_date': iso(r['E'], '%m/%d/%Y'),
        'pay_date': iso(r['F'], '%m/%d/%Y'), 'amount': str(sum(float(r.get(k) or 0) for k in ['G','H','I'])),
        'components': [r.get(k) for k in ['G','H','I']]} for r in rows], 'cusip': sorted(set(r['C'] for r in rows))}
    sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    path = HERE/'capture_extra/QQQ_distributions.json'; raw = json.loads(path.read_text())
    assert raw['cusip'] == '46090E103' and raw['currencyCode'] == 'USD'
    output['QQQ'] = {'dividends': [{'ex_date': r['exDate'], 'record_date': r['recordDate'], 'pay_date': r['payDate'],
        'amount': str(r['distributionAmountPerUnit']), 'components': {k:v for k,v in r.items() if k.endswith('Distribution')}} for r in raw['distributions']]}
    sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = {'extracted_at_utc': datetime.now(timezone.utc).isoformat(), 'sources': sources,
        'funds': output, 'diagnostics': diagnostics, 'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    with (HERE/'issuer_data.json').open('x') as f: json.dump(result, f, indent=2, sort_keys=True)
    print(json.dumps({'funds': {s:len(d['dividends']) for s,d in output.items()}, 'diagnostics': diagnostics}))


if __name__ == '__main__': main()
