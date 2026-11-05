# Quantiacs US stock data: documented access and admission gaps

Checked 2026-11-03, Asia/Shanghai. Status **NOT_ADMITTED**. This is a
documentation and source-code review, not an evaluation of actual data
coverage or a factor result. No account was created, no API credential was
used, and no market-data sample was downloaded.

## What the provider documents

The provider's [stock guide](https://quantiacs.com/documentation/en/user_guide/data_stocks.html)
describes a general NYSE/NASDAQ stock list and a market-data loader, with
an example AMEX listing. The guide's example metadata includes an exchange,
symbol, CIK and FIGI. Its fields include daily OHLC, volume, dividends,
split, cumulative split factor, and a liquidity flag. Its definition of that
flag is the top 500 stocks by traded dollar volume over the preceding full
calendar month; it is not the frozen all-US-common-stock eligibility rule.
The separate [stocks page](https://quantiacs.com/documentation/en/data/stocks.html)
documents index-specific NASDAQ-100 and S&P 500 loaders as well as the general
stock loader. Index membership and a provider's present-day list cannot by
themselves prove exchange-wide, effective-dated common-stock coverage.

The [provider's support response](https://quantiacs.com/community/topic/540/fundamental-data-incomplete/11?lang=en-GB)
says its prices are split-adjusted, not dividend-adjusted, and that dividing
OHLC by `split_cumprod` restores a historical price. It refers to the
`restore_origin_data` function. This is a provider statement and code path,
not an independent verification of exact adjustment conventions, non-split
corporate actions, missing observations, or executable opening prices.

The publicly viewable [toolbox source](https://github.com/quantiacs/toolbox/tree/9e5274c5ce102a66debc799fd2a2300969fb90f6)
was inspected at main commit `9e5274c5ce102a66debc799fd2a2300969fb90f6`.
In [`stocks.py`](https://github.com/quantiacs/toolbox/blob/9e5274c5ce102a66debc799fd2a2300969fb90f6/qnt/data/stocks.py),
the general `load_data` path applies `adjust_by_splits`; its implementation of
`restore_origin_data` reverses that multiplication for OHLC and dividends and
reverses the corresponding volume operation. The index-specific path does not
apply that same adjustment in `load_data`, so a single transformation must not
be assumed to have identical semantics across dataset types. No source bars
were obtained or round-trip checked.

[`id_translation.py`](https://github.com/quantiacs/toolbox/blob/9e5274c5ce102a66debc799fd2a2300969fb90f6/qnt/data/id_translation.py)
creates or appends `id-translation.csv` in the current working directory and
allocates `~n` suffixes on label collisions. Such local, order-dependent labels
are not independently authenticated permanent security IDs. Any later use
should run in an isolated directory, retain and audit the mapping, and assess
security identity across ticker changes and reuse.

## Access and rights

The provider's [local-development guide](https://quantiacs.com/documentation/en/user_guide/local_development.html)
and [toolbox instructions](https://github.com/quantiacs/toolbox) describe local
access using an API key retrieved from the user's Quantiacs profile. The pinned
[`common.py`](https://github.com/quantiacs/toolbox/blob/9e5274c5ce102a66debc799fd2a2300969fb90f6/qnt/data/common.py)
rejects an empty key. The current environment was checked only for the
presence of generic `API_KEY` and the names `QUANTIACS_API_KEY` / `QNT_API_KEY`;
none were set. Their values were not printed or searched in private files.
No account, signup or internal fallback was used. The `QNT_API_KEY` and
`QUANTIACS_API_KEY` names here are checks for possible local configuration;
the inspected official library reads `API_KEY`.

The provider describes free data for developing algorithms and documents local
access, but the reviewed material does not establish the underlying stock
data's redistribution rights, duration of retention, or all permitted uses.
The toolbox's MIT software license is not evidence of a license to redistribute
market observations. Any future access must follow the account's applicable
terms; those terms and actual entitlements were not verified here.

## Requirements not yet proved

Actual 2004–2025 historical coverage, delisted and merged securities,
permanent security IDs through ticker reuse, historical share/exchange type,
split and dividend event completeness and payment availability, terminal
delisting/merger proceeds, and point-in-time data revisions or publication
times all remain **UNKNOWN**. A ticker or FIGI in an example, a broad provider
coverage claim, and a mathematical adjustment routine do not establish these
requirements. Any later source admission would need permitted real samples,
version/hash receipts where allowed, independent event and identity checks,
and evidence that data was available at the frozen decision times. The
existing research protocol and its economic gates remain unchanged.
