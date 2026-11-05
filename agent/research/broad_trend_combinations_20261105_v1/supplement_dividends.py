"""Fill published historical payment dates and repair documented share units."""
import copy
from datetime import datetime, timezone
from decimal import Decimal
import re
from .register import HERE, read, save, sha


def run():
    original = read(HERE / 'dividend_inputs.json')
    output = copy.deepcopy(original)
    records = {}
    for path in sorted((HERE / 'dividendhistory_web').glob('*.json')):
        batch = read(path); parts = batch['result'].split('--------------------------------------------------------------------------------')
        assert len(parts) == len(batch['symbols'])
        for symbol, text in zip(batch['symbols'], parts):
            for line in text.splitlines():
                match = re.match(r'L\d+: (\d{4}-\d{2}-\d{2})\s*\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*\$([\d.]+)', line)
                if not match:
                    continue
                ex, pay, amount = match.groups()
                if not '2022-12-30' < ex <= '2026-09-30' or 'estimated' in line.lower():
                    continue
                key = (symbol, ex)
                row = {'ex_date': ex, 'pay_date': pay, 'amount': amount,
                    'source': 'DividendHistory published nominal cash history, matched to existing package ex-date',
                    'source_path': str(path), 'source_sha256': sha(path), 'source_line': line,
                    'primary_issuer_confirmation': False}
                if key in records:
                    assert (records[key]['amount'], records[key]['pay_date']) == (amount, pay), key
                records[key] = row
    added = []; remaining = []
    for gap in original['differences']:
        key = gap['symbol'], gap['date']
        found = records.get(key)
        if gap['issue'] == 'PACKAGE_EVENT_MISSING_PUBLISHER_PAYMENT' and found:
            # Source currency is USD; tolerate publisher rounding only, not unit changes.
            if abs(Decimal(found['amount']) - Decimal(str(gap['package_amount']))) <= Decimal('.005'):
                output['symbols'][key[0]]['rows'].append(found)
                added.append({'symbol': key[0], **found, 'package_amount': gap['package_amount']})
                continue
        remaining.append(gap)
    # WRB is an explicitly documented3:2 stock split, unlike distribution price
    # factors. Restore pre-split cash amounts from split-adjusted SA histories.
    corrections = []
    for symbol, cutoff, factor in [('WRB', '2024-07-11', Decimal('1.5')), ('AMCR', '2026-01-15', Decimal('.2'))]:
        for row in output['symbols'][symbol]['rows']:
            if row['ex_date'] >= cutoff or not row['source'].startswith('StockAnalysis'):
                continue
            before = row['amount']; row['amount'] = str(Decimal(before) * factor)
            row['extra_share_unit_correction'] = {'date': cutoff, 'ratio': str(factor),
                'basis': 'Documented actual share split; not a spinoff provider price factor'}
            corrections.append({'symbol': symbol, 'ex_date': row['ex_date'], 'before': before, 'after': row['amount']})
    for v in output['symbols'].values():
        v['rows'].sort(key=lambda r: (r['ex_date'], r['pay_date'], r['amount']))
    output.update(differences=remaining, supplemental_rows=added, unit_corrections=corrections,
        supplemented_at_utc=datetime.now(timezone.utc).isoformat(), supplement_code_sha256=sha(__file__),
        previous_input_sha256=sha(HERE / 'dividend_inputs.json'))
    save(HERE / 'dividend_inputs_v2.json', output)
    print({'supplemented_rows': len(added), 'unit_corrections': len(corrections),
        'remaining_date_differences': [(g['symbol'], g['date'], g['issue']) for g in remaining]})


if __name__ == '__main__':
    run()
