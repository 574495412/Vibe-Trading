# Databento security-master public sample: observed contents

**NOT_ADMITTED; sample inspection only.** On 2026-11-03 Asia/Shanghai, we
downloaded the direct CSV linked from the "500 US securities" sample card on
[Databento's security-master page](https://databento.com/security-master).
The page advertised "9100 records", "2024", and 500 Nasdaq stocks and ETFs;
the linked filename instead ends in `2021-06.csv`. Its actual contents at
download time, not the card, determine the following observations. The vendor
page says personal and commercial users may use the data for internal purposes
and prohibits external redistribution. This analysis retains the sample locally
under Git-ignored `data/` and reports aggregate counts only; it does not claim
a license to redistribute rows or grant rights in other Databento datasets.

The [public sample URL](https://sample-pcaps-dl.databento.com/reference/databento-secmaster-us-2021-06.csv)
returned HTTP 200, 11,712 bytes, SHA-256
`5a31c3420d270d7956d2c928b2231fd5b1249b14680f1ae45092a40206d16450`.
The server supplied `Last-Modified: Sun, 01 Jan 2023 00:00:00 GMT`, which is
HTTP metadata, not proof of data creation, its original publication date, or an
immutable vendor checksum. Its 50-column CSV contains **28 records**, **5
distinct security IDs**, **6 listing IDs**, **5 issuer IDs** and **4 literal
`symbol` values**. The sample does not match the counts on the page card.
There are 25 records classified `ETF` and 3 classified `EQS`; these are
vendor-labeled record counts, not the count of unique instruments or an audit
of their classifications. Its `ts_effective` field has no 2022–2025 records,
and it cannot supply a complete OOS universe. It contains neither OHLC prices nor terminal
delisting consideration or account-specific payment times.

| UTC field | Nonempty rows | Minimum | Maximum |
| --- | ---: | --- | --- |
| `ts_effective` | 28 | 2015-02-23 00:00:00 | 2021-06-30 00:00:00 |
| `ts_record` | 28 | 2015-02-23 00:00:00 | 2021-07-01 13:08:16 |
| `ts_created` | 28 | 2025-02-11 15:53:40.323025 | 2025-02-11 22:53:30.723718 |

The provider's [field definitions](https://databento.com/docs/schemas/security-master)
describe `ts_effective` as the effective time, `ts_record` as the time the
record last changed, and `ts_created` as the time the record was added to the
database. Across these rows, `ts_record` is later than `ts_effective` in 26,
equal in one and earlier in one; `ts_created` is later than both in all 28.
The 2025 database-creation dates do **not** prove the underlying facts could
not have been known in 2021, but these sample bytes alone also do not prove
what the provider published then or preserve independently verified historical
revisions. The 2025 values do not by themselves explain the older HTTP
Last-Modified metadata.

All 28 rows have nonempty listing ID, security ID, symbol, ISIN and `us_code`;
27 have a nonempty FIGI field. Counts describe presence only, not validity,
correct historical mapping, eligibility, usable time or coverage. The file is
a tiny static example: it cannot verify the documented full service, establish
that a 2021 listing was tradable, backfill the frozen all-US universe or admit
factor results. In particular, do not label `ts_effective` as `known_at`
without independently verifying availability and version semantics.

## Reproduce

With the downloaded file in the ignored directory, the following uses only the
Python standard library and prints aggregate metadata rather than source rows:

```sh
python3 - <<'PY'
import collections, csv, hashlib
from datetime import datetime
from pathlib import Path

p = Path('agent/research/high_quality_factors/data/databento_secmaster_public_sample_20261103/databento-secmaster-us-2021-06.csv')
raw = p.read_bytes()
assert len(raw) == 11712
assert hashlib.sha256(raw).hexdigest() == '5a31c3420d270d7956d2c928b2231fd5b1249b14680f1ae45092a40206d16450'
with p.open(encoding='utf-8-sig', newline='') as f:
    reader = csv.DictReader(f)
    cols, rows = reader.fieldnames, list(reader)
print('columns', len(cols), 'rows', len(rows))
for field in ('security_id', 'listing_id', 'issuer_id', 'symbol', 'nasdaq_symbol', 'isin', 'us_code', 'figi'):
    values = [r[field] for r in rows if r[field].strip()]
    print(field, 'nonempty', len(values), 'distinct', len(set(values)))
for field in ('ts_effective', 'ts_record', 'ts_created'):
    values = [datetime.fromisoformat(r[field].replace('Z', '+00:00')) for r in rows]
    print(field, 'min', min(values).isoformat(), 'max', max(values).isoformat())
print('security_type_records', dict(collections.Counter(r['security_type'] for r in rows)))
print('record_after_effective', sum(datetime.fromisoformat(r['ts_record']) > datetime.fromisoformat(r['ts_effective']) for r in rows))
print('created_after_record', sum(datetime.fromisoformat(r['ts_created']) > datetime.fromisoformat(r['ts_record']) for r in rows))
assert hashlib.sha256(p.read_bytes()).hexdigest() == hashlib.sha256(raw).hexdigest()
PY
```

No account was created, no API credential used and no factor, return, price
join or account replay was run. The research and economic gates remain
**UNKNOWN**.
