# ATVI: missing observations, exchange status and cash merger rights

**Status: diagnostic evidence only; NOT_ADMITTED.** This case checks a public
source against an existing local provider snapshot. It is not a security-master
mapping, an execution record, a payment record, an account backtest or an
assessment of a factor. A ticker match is a lead, not proof of permanent identity.
No provider price values are reproduced here.

## Primary evidence

* [Nasdaq Equity Corporate Actions Alert 2023-588](https://nasdaqtrader.com/TraderNews.aspx?id=ECA2023-588), dated 2023-10-13, identifies ATVI common stock and reports that the merger closed before the open on October 13; the stock was halted immediately after the 8 p.m. after-hours session on October 12, remained halted October 13, and was to be suspended effective October 16. It reports $95 consideration per share and October 12 as the last trading date. The alert supplies a publication **date**, not an intraday publication timestamp. The exchange-local clock is normally Eastern; the alert does not explicitly state a time zone for 8 p.m. Do not use this page alone to assert when the alert became available intraday.
* [Activision Blizzard SEC Form 8-K](https://www.sec.gov/Archives/edgar/data/718877/000110465923108985/tm2328253d1_8k.htm) reports completion on 2023-10-13 and conversion of eligible outstanding shares into a right to $95 cash per share, without interest; the filing describes exclusions including treasury, acquirer-owned and certain appraisal shares. The [SEC filing index](https://www.sec.gov/Archives/edgar/data/718877/0001104659-23-108985-index.htm) identifies CIK 0000718877 and accession 0001104659-23-108985, with acceptance shown as 2023-10-13 08:34:52. The index does not itself label the timestamp's time zone; any automated use must confirm EDGAR's clock convention and point-in-time availability. Neither source establishes actual cash availability in a particular account. A legal right is not spendable cash.

## Reproducible comparison to local source files

The local Johnbrick S&P 500 snapshot is `data/sp500_20261031/`. These file
hashes were recomputed for this check:

| File | SHA-256 |
| --- | --- |
| `prices.parquet` | `65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26` |
| `membership_intervals.parquet` | `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0` |
| `no_trade_days.csv` | `e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1` |

From repository root, using Python with pandas and PyArrow, run:

```sh
shasum -a 256 agent/research/high_quality_factors/data/sp500_20261031/{prices.parquet,membership_intervals.parquet,no_trade_days.csv}
python - <<'PY'
from pathlib import Path
import pandas as pd
import pyarrow.dataset as ds
p = Path('agent/research/high_quality_factors/data/sp500_20261031')
d = ds.dataset(p / 'prices.parquet', format='parquet')
t = d.to_table(filter=ds.field('ticker') == 'ATVI',
               columns=['date', 'open', 'close', 'volume', 'source']).to_pandas()
t = t[(t.date >= pd.Timestamp('2023-10-10')) & (t.date <= pd.Timestamp('2023-10-20'))]
print('daily presence:', [(str(x.date.date()),
      bool(pd.notna(x.open) and x.open > 0),
      bool(pd.notna(x.close) and x.close > 0),
      bool(pd.notna(x.volume) and x.volume > 0), x.source) for x in t.itertuples()])
f = pd.read_csv(p / 'no_trade_days.csv')
print('ATVI no-trade records:', f[f.ticker == 'ATVI'].to_dict('records'))
i = pd.read_parquet(p / 'membership_intervals.parquet')
print('ATVI membership:', i[(i.ticker == 'ATVI') &
      (i.end >= pd.Timestamp('2023-10-01'))].to_dict('records'))
PY
```

The query returned provider rows for October 10, 11 and 12, each with positive
open, close and volume, labeled `tiingo`; it returned no rows for October 13–20.
The CSV returned no ATVI records. The interval query returned start
2015-08-31 and end 2023-10-18. The existing research interprets such intervals
as `[start, end)`; the provider may apply its own index methodology and this
comparison does **not** establish that its interval is incorrect. It does
establish that index membership, trading status and ownership rights are
separate concepts and cannot be inferred from one another.

## Account implication and remaining gap

A held position at the merger needs a documented action converting the eligible
shares to the proper receivable; execution on the halted stock cannot be
assumed, and the receivable cannot fund subsequent purchases before the account's
actual cash availability. Filling missing prices forward, assigning a zero
return, treating a missing `no_trade_days.csv` record as proof of tradability,
or treating the $95 right as immediately usable cash can each misstate the
account path. The case does not quantify a realized account error: no actual
account, eligibility, payment time or order fills were established.

A useful follow-up is an explicitly unadmitted source adapter that records the
original Nasdaq alert and SEC filing bytes and hashes, accession, security
identifiers, document dates and exact observed facts with unresolved fields.
It must not invent an intraday alert timestamp, permanent-security mapping or
payment time; resolving the payment requires additional authorized evidence.
One event cannot establish complete historical coverage. The existing frozen
research contract and admission status are unchanged.
