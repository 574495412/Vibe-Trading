# Public sample: corporate-action data semantics check

Checked 2026-11-03 for a narrow data-interface exercise, not for factor
selection, returns or an economic account. [HistoricalData.net's free stock
sample](https://historicaldata.net/samples.html) contains TSLA, KO, SPY and
TWTR for July–December 2022. Its 127 sessions are too short for this project's
252-bar momentum warm-up and its securities are not the frozen universe.

## Retrieval, integrity and license

Source archive:
`https://historicaldata.net/file/stocks_sample_2022H2.zip`.
Downloaded only to `/tmp/vibe_stocks_sample_2022H2.zip`. SHA-256 of the ZIP:
`3640e34b8de32d86a3e1fd83e68e99013e5c130f72ed3a93287a2b651b24f843`.
Independently recomputing the sizes and SHA-256 values of all eight CSVs in
the ZIP matched its embedded `manifest.json` (8/8). This verifies internal
integrity relative to that manifest; it does not authenticate the publisher,
independently prove accuracy, or establish historical event completeness.

The publisher [permits evaluation of its free samples but restricts
redistribution](https://historicaldata.net/terms.html). No archive or CSV is
stored in this repository. The few values below are limited explanatory examples,
not a replacement for the source; readers should fetch their own archive and
check the applicable terms before any sharing.

## Checks against issuer/exchange disclosures

* **TSLA split.** The sample's 2022-08-25 split is `1:3` (`from:to`): one
  old share becomes three. The prior session's raw close is 891.29, while its
  displayed adjusted close is 297.0967, consistent with a 1/3 split factor to
  four decimals. On 2022-08-25 raw and adjusted closes are both 296.07. [Tesla's
  release](https://ir.tesla.com/press-release/tesla-announces-three-one-stock-split)
  independently confirms the three-for-one split and adjusted trading beginning
  August 25. These data say nothing about a specific investor's fill.
* **KO distributions.** Two sample rows carry $0.44 per share on 2022-09-15
  and 2022-11-30. The sample README defines these dates as **ex-dates**, not
  payment dates, and says it does not publish payment or declaration dates.
  Coca-Cola specifies payable dates of [2022-10-03](https://investors.coca-colacompany.com/news-events/press-releases/detail/1062/coca-cola-board-of-directors-declares-regular-quarterly-dividend)
  and [2022-12-15](https://investors.coca-colacompany.com/filings-reports/quarterly-filings-10-q/content/0000021344-22-000042/0000021344-22-000042.pdf)
  respectively. A replay may recognize the entitlement on the ex-date, but
  must not treat the amount as spendable cash until a separately verified
  payment date and entitlement convention support it.
* **TWTR end of trading.** Its sample contains 83 daily bars, ending
  2022-10-27; the file name says delisted 2022-10-31. The sample has no
  merger-consideration field or payment date. An [SEC filing](https://www.sec.gov/Archives/edgar/data/1418091/000119312522272772/d411753d8k.htm)
  reports the October 27 merger and $54.20 per share consideration, subject to
  the filing's stated exceptions. That fact does not establish when a particular
  account received cash. Missing bars cannot be converted to zero, final-close
  liquidation or a same-day cash credit without separately verified terms.

The archive README says adjusted values are calculated through later events
outside this six-month sample; KO and SPY adjustments therefore contain
information after the sample period. Adjusted prices are not automatically
point-in-time levels. Its event table also does not establish announcement or
revision timestamps. Treat data vintage and each information-availability date
as separate inputs, not conclusions inferred from the row's date.

## Reproduce the manifest check without unpacking the raw data

Run the commands below locally. The check reads the eight members in memory;
it does not run publisher-supplied code or write CSVs into the workspace. A
changed ZIP hash must be investigated instead of silently accepting a newer
snapshot.

```sh
curl -fsSL --max-time 60 -o /tmp/vibe_stocks_sample_2022H2.zip \
  https://historicaldata.net/file/stocks_sample_2022H2.zip
python3 - <<'PY'
import hashlib
import json
import csv
import io
from pathlib import Path
from zipfile import ZipFile

path = Path('/tmp/vibe_stocks_sample_2022H2.zip')
expected = '3640e34b8de32d86a3e1fd83e68e99013e5c130f72ed3a93287a2b651b24f843'
if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
    raise SystemExit('ZIP hash mismatch: do not use this version')
with ZipFile(path) as archive:
    manifest = json.loads(archive.read('manifest.json'))
    assert len(manifest['files']) == 8
    for entry in manifest['files']:
        data = archive.read(entry['name'])
        if len(data) != entry['bytes'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise SystemExit('member mismatch: ' + entry['name'])
    def rows(name):
        return list(csv.DictReader(io.StringIO(archive.read(name).decode('ascii'))))
    tsla = {row['date']: row for row in rows('day_by_symbol/TSLA_day.csv')}
    ko = {row['date']: row for row in rows('day_by_symbol/KO_day.csv')}
    twtr = rows('day_by_symbol/TWTR_day_delisted_2022-10-31.csv')
    assert tsla['2022-08-25']['split'] == '1:3'
    assert abs(float(tsla['2022-08-24']['adj_close']) - float(tsla['2022-08-24']['close']) / 3) < 0.0001
    assert all(ko[date]['dividend'] == '0.44' for date in ('2022-09-15', '2022-11-30'))
    assert len(twtr) == 83 and twtr[-1]['date'] == '2022-10-27'
print('ZIP hash verified; 8/8 member hashes and sizes match the embedded manifest')
print('TSLA split, KO ex-date amounts and TWTR last-bar spot checks passed')
PY
```
