#!/usr/bin/env python3
"""Profile immutable downloaded halt records; never infer fills or inject a replay."""
import collections
import csv
import datetime as dt
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data' / 'quant_lodge_halts_8344d84'
COMMIT = '8344d84c753753af9594e6018950b16635a66907'
HASHES = {
 '2019.csv':'a1c981d85ae68db3a865b485422900b9ee90d1393d4491058248695b97ad8171',
 '2020.csv':'0cf4e0728ed3249c80b3dd86e2a186ac97fffe87b0b1ce178e34263617ea2931',
 '2021.csv':'cc0c49f1614b70e1520a218d51e3cf73894a48e49d80190955db5a92751fae09',
 '2022.csv':'6016d97c91c965a335dc79f0c0166fcca38f2f368149a01b2408941a76527e63',
 '2023.csv':'0432a2ff54898361f8e2318d1d595ef5008aed71f97ff1986bfeceb735f1add5',
 '2024.csv':'867ffbcc7cd298e597e9f92ae504eaaf4b846cddc1def4816455e596546867b5',
 '2025.csv':'cfc1da097554a1e7b5949d01465a0de0065cc06c183111bf06dfd272178a1e26',
 'nasdaq_tradehalts_20230310_retrieved_20261103.xml':'35517eca9d19f3be76e047780d054f2c410b50576fa0adb3f22a0efa577ccd75',
}

def checked_bytes(path):
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != HASHES[path.name]:
        raise ValueError(f'hash mismatch: {path.name}: {actual}')
    return data

def profile(rows, year):
    keys = collections.Counter((r['symbol'].strip().upper(), r['halt_date'], r['halt_time']) for r in rows)
    raw_keys = collections.Counter(tuple(sorted(r.items())) for r in rows)
    issues = collections.Counter()
    parsed_ingest = []
    sources = collections.Counter()
    dates = []
    for r in rows:
        sources[r['fuentes']] += 1
        if not r['symbol'].strip(): issues['blank_symbol'] += 1
        try:
            day = dt.date.fromisoformat(r['halt_date'])
            dates.append(day.isoformat())
            if day.year != year: issues['wrong_partition_year'] += 1
        except ValueError:
            issues['invalid_halt_date'] += 1
        try: dt.time.fromisoformat(r['halt_time'])
        except ValueError: issues['invalid_halt_time'] += 1
        if r['halt_ms']: issues['nonempty_halt_ms'] += 1
        if not r['resume_date']: issues['missing_resume_date'] += 1
        if not r['resume_trade_time']: issues['missing_resume_trade_time'] += 1
        if r['resume_date'] and r['resume_trade_time']: issues['both_resume_fields_present'] += 1
        if r['resume_date']:
            try:
                end = dt.date.fromisoformat(r['resume_date'])
                if end.isoformat() < r['halt_date']: issues['resume_date_before_halt_date'] += 1
                if end.isoformat() > r['halt_date']: issues['resume_date_after_halt_date'] += 1
            except ValueError: issues['invalid_resume_date'] += 1
        if r['resume_trade_time']:
            try: dt.time.fromisoformat(r['resume_trade_time'])
            except ValueError: issues['invalid_resume_trade_time'] += 1
        try:
            ing = dt.datetime.fromisoformat(r['ingested_at'])
            parsed_ingest.append(r['ingested_at'])
            if ing.date().isoformat() > r['halt_date']: issues['ingested_after_halt_day'] += 1
            if ing.tzinfo is None: issues['ingested_timezone_unspecified'] += 1
        except ValueError: issues['invalid_ingested_at'] += 1
    all_checks = ['blank_symbol','wrong_partition_year','invalid_halt_date','invalid_halt_time','nonempty_halt_ms','missing_resume_date','missing_resume_trade_time','both_resume_fields_present','resume_date_before_halt_date','resume_date_after_halt_date','invalid_resume_date','invalid_resume_trade_time','ingested_after_halt_day','ingested_timezone_unspecified','invalid_ingested_at']
    return {'rows':len(rows), 'unique_candidate_keys':len(keys),
        'duplicate_candidate_keys':sum(v > 1 for v in keys.values()),
        'rows_with_duplicate_candidate_key':sum(v for v in keys.values() if v > 1),
        'exact_duplicate_extra_rows':sum(v-1 for v in raw_keys.values()),
        'first_halt_date':min(dates, default=None), 'last_halt_date':max(dates, default=None),
        'min_ingested_at':min(parsed_ingest, default=None), 'max_ingested_at':max(parsed_ingest, default=None),
        'source_labels':dict(sorted(sources.items())), 'checks':{k:issues[k] for k in all_checks}}

def official_sivb(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper(): raise ValueError('unexpected XML declaration')
    root = ET.fromstring(data)
    ns = '{http://www.nasdaqtrader.com/}'
    hits = [item for item in root.findall('./channel/item') if item.findtext(ns+'IssueSymbol') == 'SIVB']
    if len(hits) != 1: raise ValueError(f'expected exactly one SIVB item, got {len(hits)}')
    item = hits[0]
    fields = ['IssueSymbol','HaltDate','HaltTime','ReasonCode','ResumptionDate','ResumptionQuoteTime','ResumptionTradeTime']
    return {'item_count':len(root.findall('./channel/item')), 'channel_pubDate':root.findtext('./channel/pubDate'),
            'item_pubDate':item.findtext('pubDate'), 'fields':{f:item.findtext(ns+f) for f in fields}}

def main():
    result = {'source_commit':COMMIT,'files':HASHES,'years':{},
      'official_snapshot_retrieved_utc_date':'2026-11-02',
      'grain':'candidate normalized symbol + halt_date + halt_time, second resolution; not verified permanent identity',
      'limitations':['Post-hoc snapshot; event date is not evidence of contemporaneous availability.', 'Blank resumption is unknown, not proof of permanent halt.', 'Not used to infer prices, fills, performance, or as replay input.']}
    for year in range(2019, 2026):
        raw = checked_bytes(DATA / f'{year}.csv')
        rows = list(csv.DictReader(raw.decode('utf-8-sig').splitlines()))
        result['years'][str(year)] = profile(rows, year)
        if year == 2023:
            hits = [r for r in rows if r['symbol']=='SIVB' and r['halt_date']=='2023-03-10']
            if len(hits) != 1: raise ValueError(f'expected one SIVB row, got {len(hits)}')
            fields = ['symbol','symbol_raw','halt_date','halt_time','reason_code','resume_date','resume_trade_time','fuentes','ingested_at','resolucion']
            result['source_sivb'] = {f:hits[0][f] for f in fields}
    result['official_sivb'] = official_sivb(checked_bytes(DATA / 'nasdaq_tradehalts_20230310_retrieved_20261103.xml'))
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))

if __name__ == '__main__': main()
