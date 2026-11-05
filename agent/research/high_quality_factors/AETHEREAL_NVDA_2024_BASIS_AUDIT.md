# Aethereal and Johnbrick: NVDA price basis at a frozen OOS decision date

**NOT_ADMITTED; a retrospective single-label data-quality check.** This
examines actual local data and public documents, not factor signals, account
returns or observed fills. A ticker text match is not a general-purpose
permanent security identifier. The two price files could share a data source.

The frozen monthly schedule includes the close of 2024-05-31 and the following
session, 2024-06-03. The local Johnbrick membership table contains an `NVDA`
interval beginning 2001-11-30 with an open-ended end. This is the provider's
index-label claim, not independent proof of security identity or of the
exchange-wide common-stock universe.

| Date / field | Aethereal | Johnbrick (`source=yahoo`) | Independent reference |
| --- | ---: | ---: | --- |
| 2024-05-31 close | 109.633 | 109.633003 | $1,096.33 |
| 2024-06-03 open | 113.621 | 113.621002 | **Not established** |
| 2024-06-03 close | 115.000 | 115.000000 | $1,150.00 |
| 2024-06-07 close | 120.888 | 120.888000 | $1,208.88 |
| 2024-06-10 close | 121.790 | 121.790001 | Not checked |

The May 31 close is stated in a [Citi SEC-filed pricing supplement](https://www.sec.gov/Archives/edgar/data/831001/000095010324007749/dp212305_424b2-us2490205d.htm);
the June 3 and 7 closes are stated in SEC-filed notes using Bloomberg as
their reported source, [June 3](https://www.sec.gov/Archives/edgar/data/1045520/000110465924068549/tm2416207d4_424b2.htm)
and [June 7](https://www.sec.gov/Archives/edgar/data/1045520/000110465924070719/tm2416207d10_424b2.htm).
These are third-party reports, not SEC verification of the original market
prints; they also do not establish historical availability of either local
data snapshot. [NVIDIA's own FAQ](https://s201.q4cdn.com/141608511/files/doc_downloads/2024/05/NVIDIA-2024-Stock-Split-FAQ.pdf)
describes a 10-for-1 split and expected commencement of split-adjusted trading
on June 10. The Johnbrick record reports `stock_splits=10` on June 10.

The two local **close** values on each checked pre-split date are consistent
with a tenfold retrospective split adjustment, not the contemporaneous
per-share closes in the independent reports. This is a concrete example of
two matching files sharing a non-as-traded basis. The frozen account uses
signal-close prices to mark holdings and size next-open requests, and handles
splits separately. Feeding these displayed close values directly as raw
pre-split prices while also applying a 10-for-1 share action would mix units;
it is not a faithful reconstruction. This observation does not establish
whether the factor would select NVDA, quantify an actual account error, or
prove every record in either source has the same basis.

The local June 3 `open` values agree closely, but **we did not find an
independent authorized record of the opening price** in this check. Multiplying
either value by ten is only a conditional hypothesis, not an independently
confirmed historical open or fill. Price agreement does not authenticate the
source, the open's basis, its publication time, the opening auction, or the
availability of a broker fill. No adjustment or price was inserted into the
frozen research account.

## Reproduce the local observations

From the repository root, using pandas and PyArrow, with the three previously
downloaded files retained under ignored `data/`:

```sh
PYTHONPATH=agent python - <<'PY'
from hashlib import sha256
from pathlib import Path
import pandas as pd
import pyarrow.dataset as ds

base = Path('agent/research/high_quality_factors/data')
inputs = {
    'aethereal': (base / 'aethereal_20261103/sp500-stock-prices.parquet',
                  '07eedb3d00d061e33293d95ffd8e21667b5ed418520618f29f236314b202fe43'),
    'johnbrick': (base / 'sp500_20261031/prices.parquet',
                  '65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26'),
    'membership': (base / 'sp500_20261031/membership_intervals.parquet',
                   '1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0'),
}
def verify():
    for name, (path, expected) in inputs.items():
        h = sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
        assert h.hexdigest() == expected, name
verify()
days = pd.to_datetime(['2024-05-31', '2024-06-03', '2024-06-07', '2024-06-10'])
for name in ('aethereal', 'johnbrick'):
    table = ds.dataset(inputs[name][0], format='parquet')
    fields = [x for x in ('date', 'ticker', 'open', 'close', 'source', 'stock_splits')
              if x in table.schema.names]
    rows = table.to_table(filter=ds.field('ticker') == 'NVDA', columns=fields).to_pandas()
    rows['date'] = pd.to_datetime(rows['date'])
    selected = rows[rows.date.isin(days)].sort_values('date')
    assert len(selected) == len(days) and selected.date.is_unique
    print(name, selected.to_string(index=False))
membership = pd.read_parquet(inputs['membership'][0])
intervals = membership[membership.ticker == 'NVDA']
print('provider membership:', intervals.to_string(index=False))
verify()
PY
```

The input hashes identify local bytes, not source accuracy, data rights,
source-to-panel transformations, or historical point-in-time availability.
