# WIKI price basis and corporate-action timing: AAPL 2014

**Diagnostic only; NOT_ADMITTED.** This post-hoc check compares five rows
from the already downloaded WIKI mirror with public issuer and exchange-data
documentation. It does not calculate the factor, a portfolio return or a
tradable account, and cannot establish market-wide source quality.

The inspected ZIP is `data/wiki_marketneutral_20261103/wiki_archive.zip`,
SHA-256 `adfd226694c6f3ec2c56b585d973764180a39a3ec516601721e90096dc1de94f`.
See [the archive audit](WIKI_MARKETNEUTRAL_ARCHIVE_AUDIT.md) for mirror
provenance, the Kaggle license field, hash, scope and limitations. The hash
identifies the local bytes, not a publisher-authenticated original. A ticker
text match alone does not establish a security-level identity for other rows.

## Split and price fields

The mirror's `AAPL` rows show `close` of $645.57 on 2014-06-06 and $93.70 on
2014-06-09. Its 2014-06-09 `split_ratio` is 7. The corresponding `adj_close`
values are approximately $86.804445414535 and $88.193434867471. The ratios
`adj_close / close` on those two days are approximately 0.134461708900 and
0.941231962300, a sevenfold difference. Its June 6 `open` is $649.90 and
`adj_open` approximately $87.386664614072; these fields are not interchangeable.

Apple's [April 2014 announcement](https://www.apple.com/sg/newsroom/2014/04/23Apple-Expands-Capital-Return-Program-to-Over-130-Billion/)
and [investor FAQ](https://investor.apple.com/investor-relations/faq/default.aspx)
confirm that Apple stock began trading on a seven-for-one basis on June 9.
This supports the *observed basis change for this example*, not a blanket
claim that every unadjusted-looking row is a verified executable price.
For a second price point, a later [SEC-filed note](https://www.sec.gov/Archives/edgar/data/1000275/000114036117021898/form424b2.htm)
reports the September 30, 2014 period-end close as $100.75, matching this
mirror's `close`; the mirror's `adj_close` is $95.300856934270. The filing
is a retrospective third-party source and does not establish opening fills or
point-in-time source versions.

## Dividend and the timing boundary

The mirror records `ex-dividend = 0.47` on 2014-08-07. Nasdaq's official
[Sharadar adjustment explanation](https://data.nasdaq.com/databases/SEP/documentation?anchor=sample-data)
also uses an AAPL $0.47 dividend on that date as an example; Apple's [dividend
history](https://investor.apple.com/dividend-history/default.aspx) lists a
record date of August 11 and payable date of August 14, 2014. The mirror's
price row does not contain the payable date or any account-specific cash
availability timestamp. An ex-date observation cannot be treated as spendable
cash on that date.

In the mirror, `adj_close/close` rises from approximately 0.941231962300 on
August 6 to 0.945914212747 on August 7. Their ratio is approximately
0.995050026330, equal to `94.48 / (94.48 + 0.47)` using the mirror's August 7
close and dividend. This is consistent with a retrospective distribution
adjustment, and the pre-event multiplier uses an event and end-of-day value
not present in a bare August 6 row. It does **not** prove the mirror's full
adjustment methodology or the availability of an original August 6 data vintage.

A common later multiplicative adjustment applied equally to both endpoints
of the *same security's* momentum ratio cancels algebraically; this case does
not establish that the frozen factor necessarily has lookahead or that its
ranking changes. Historical corrections, inconsistent event treatment,
security changes, rounding and missing observations remain separate issues.
The mirror contains no publication or revision timestamps and cannot certify
which raw or adjusted values were available at any historical signal close.
It also ends in 2018, before the frozen 2022–2025 OOS interval. Do not infer
an admitted, vintage-aware price panel or broker fill from this example.

## Reproduce the five-row inspection

From the repository root, with the ignored ZIP present:

```sh
python3 - <<'PY'
import csv, hashlib, io, zipfile
from pathlib import Path
p = Path('agent/research/high_quality_factors/data/wiki_marketneutral_20261103/wiki_archive.zip')
expected = 'adfd226694c6f3ec2c56b585d973764180a39a3ec516601721e90096dc1de94f'
def digest():
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()
assert digest() == expected
dates = {'2014-06-06', '2014-06-09', '2014-08-06', '2014-08-07', '2014-09-30'}
rows = []
with zipfile.ZipFile(p) as archive:
    with archive.open('WIKI_PRICES.csv') as member:
        for row in csv.DictReader(io.TextIOWrapper(member, encoding='utf-8', newline='')):
            if row['ticker'] == 'AAPL' and row['date'] in dates:
                rows.append({key: row[key] for key in ('ticker', 'date', 'open', 'close',
                             'ex-dividend', 'split_ratio', 'adj_open', 'adj_close')})
assert len(rows) == len(dates) and {r['date'] for r in rows} == dates
assert digest() == expected
for row in sorted(rows, key=lambda r: r['date']):
    print(row)
PY
```

The ZIP member is read through EOF, so Python also checks the member CRC;
this is a byte integrity check, not historical provenance authentication.
