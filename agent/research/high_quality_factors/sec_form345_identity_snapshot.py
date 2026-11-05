"""Audit issuer-ticker evidence, never infer security identity or prices.

A fixed public mirror of an SEC-derived archive is paired with a fixed S&P
membership snapshot. Same-quarter filings strictly before the signal date are
counted; nothing is propagated forward or used to calculate factor results.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'data/sec_form345_identity/2022q1_form345_mirror.zip'
MEMBERSHIP = ROOT / 'data/sp500_20261031/membership_intervals.parquet'
HASHES = {
    ARCHIVE: 'bc733530b3360ec59b624041043a4b50619feba4cd8a13aea441d171d6d2c2c5',
    MEMBERSHIP: '1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0',
}
DAY = pd.Timestamp('2022-03-31')
COLUMNS = ['ACCESSION_NUMBER', 'FILING_DATE', 'ISSUERCIK', 'ISSUERNAME', 'ISSUERTRADINGSYMBOL']


def check_hashes() -> None:
    for path, expected in HASHES.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'hash mismatch: {path.name}')


def audit(membership: pd.DataFrame, filings: pd.DataFrame) -> dict:
    if not {'ticker', 'start', 'end'} <= set(membership) or not set(COLUMNS) <= set(filings):
        raise ValueError('missing required source columns')
    m = membership.copy()
    m['start'] = pd.to_datetime(m['start'], errors='raise')
    m['end'] = pd.to_datetime(m['end'], errors='raise')
    active = m[(m.start <= DAY) & (m.end.isna() | (DAY < m.end))]
    if active.ticker.isna().any() or active.ticker.duplicated().any():
        raise ValueError('missing or duplicate active membership label')
    f = filings.copy()
    f['filing_day'] = pd.to_datetime(f['FILING_DATE'], format='%d-%b-%Y', errors='raise')
    if f.filing_day.isna().any() or f.ACCESSION_NUMBER.isna().any() or f.ACCESSION_NUMBER.duplicated().any():
        raise ValueError('missing or duplicate filing key or date')
    # Previous-day date rule is conservative about missing intraday acceptance
    # timestamps, but does not prove when the extracted dataset was available.
    f = f[(f.filing_day >= pd.Timestamp('2022-01-01')) & (f.filing_day < DAY)].copy()
    f['symbol'] = f.ISSUERTRADINGSYMBOL.fillna('').str.strip()
    f['cik_raw'] = f.ISSUERCIK.fillna('').str.strip()
    valid_cik = f.cik_raw.str.fullmatch(r'\d{1,10}', na=False)
    f['cik'] = f.cik_raw.where(valid_cik, '').str.zfill(10).where(valid_cik, '')
    f['issuer_name'] = f.ISSUERNAME.fillna('').str.strip()
    f = f[(f.symbol != '') & (f.cik != '')]
    grouped = {symbol: g for symbol, g in f.groupby('symbol', sort=False)}
    labels = []
    for symbol in sorted(active.ticker.astype(str)):
        g = grouped.get(symbol)
        if g is None:
            labels.append({'ticker': symbol, 'class': 'no_exact_filing', 'ciks': [], 'filings': 0})
            continue
        ciks = sorted(g.cik.unique().tolist())
        labels.append({'ticker': symbol, 'class': 'one_cik' if len(ciks) == 1 else 'multiple_ciks',
                       'ciks': ciks, 'filings': len(g)})
    counts = {kind: sum(r['class'] == kind for r in labels)
              for kind in ['one_cik', 'multiple_ciks', 'no_exact_filing']}
    conflicts = {}
    for row in labels:
        if row['class'] == 'multiple_ciks':
            g = grouped[row['ticker']]
            conflicts[row['ticker']] = {cik: sorted(g.loc[g.cik == cik, 'issuer_name'].unique().tolist())
                                         for cik in row['ciks']}
    return {
        'status': 'UNVERIFIED_ISSUER_LEADS_ONLY', 'snapshot_date': str(DAY.date()),
        'filings_from': '2022-01-01', 'filings_strictly_before': str(DAY.date()),
        'active_labels': len(labels), 'counts': counts, 'conflicting_cik_names': conflicts,
        'labels': labels,
        'normalization': 'CIK left-zero padded to 10 digits; symbols exact after whitespace trim',
        'membership_interval': '[start,end)',
        'limitations': 'CIK identifies issuer not individual security; snapshot is retrospective; no '
                       'filing acceptance timestamp or SEC-source verification, no interval propagation, '
                       'no proof of price identity or trading state.',
    }


def main() -> None:
    check_hashes()
    with zipfile.ZipFile(ARCHIVE) as z, z.open('SUBMISSION.tsv') as f:
        filings = pd.read_csv(f, sep='\t', dtype=str, keep_default_na=False, usecols=COLUMNS)
    result = audit(pd.read_parquet(MEMBERSHIP), filings)
    check_hashes()
    result['source_sha256'] = {p.name: h for p, h in HASHES.items()}
    result['mirror_commit'] = '4f25f3c8307d642a3801a7ce2b5a5a2f6fc8c772'
    text = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(text, encoding='utf-8')
    elif len(sys.argv) != 1:
        raise SystemExit('usage: python sec_form345_identity_snapshot.py [output.json]')
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
