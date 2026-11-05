# Tiingo supported-ticker source: access and scope audit

Checked 2026-11-03 Asia/Shanghai. Result: **NOT_ADMITTED; data-file access and
retention rights unverified**. This note uses public documentation only. The
ZIP was not downloaded, extracted, hashed or compared with any other dataset;
its actual columns, row count and historical coverage are therefore unknown.

## Official source and data semantics

Tiingo's [general documentation](https://www.tiingo.com/documentation/) and
[end-of-day documentation](https://www.tiingo.com/documentation/end-of-day)
both link to the daily-updated
[`supported_tickers.zip`](https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip).
The end-of-day page says the list includes both currently covered symbols and
reservations for potential future expansion; presence in the list alone does
not establish current API availability.

The end-of-day page describes `ticker`, `name`, `exchangeCode`, `startDate`
and `endDate` as fields of its **metadata API response**. It defines the two
dates as the earliest and latest price observations, not security listing
intervals or historical index membership. We did not inspect the ZIP, so we
do not claim that its schema or contents match the API response, nor infer any
specific security's coverage from that documentation.

The [symbology documentation](https://www.tiingo.com/documentation/appendix/symbology)
describes class-specific ticker formatting and says delisted data support is
limited for recycled tickers. A ticker string or first/last observed bar is not
an independently verified permanent security identifier, historical universe
membership record, complete delisting outcome, corporate-action history or
timestamped point-in-time data vintage. These documentation statements do not
establish that the frozen 2004–2025 research contract can be satisfied.

The EOD price API requires a token. Its documentation says most US equity
prices are available at 5:30 p.m. Eastern and may be corrected until 8 p.m.;
raw and adjusted prices are provided. A downloaded present-day history does
not establish what was known at the frozen 4 p.m. signal time, or preserve
historical revisions. The [changelog](https://www.tiingo.com/documentation/general/changelog)
states EOD history can be queried by `permaTicker` for accounts with that
feature enabled; availability on a free account is unverified. The provider's
[article](https://www.tiingo.com/blog/python-finance/) describes a free tier
with 500 unique symbols per month; that does not establish full-universe or
delisting coverage.

## Rights and decision

The [terms of use](https://app.tiingo.com/tos/) distinguish Starter/Trial
from eligible paid plans. Section 1.6 states storage and derived-output
restrictions, and specifically restricts use of Tiingo data to validate or
reconcile another dataset. The general documentation also restricts
redistribution for personal/internal plans. The workspace does not establish
an eligible plan, separate written permission, or whether this publicly
reachable, unauthenticated ZIP has a separate exception. We do **not** assert
that the full service terms necessarily apply to that specific public file;
the applicable license remains unverified.

Because the request was conditioned on permitted personal research use, no
persistent copy or source-derived results have been created. No download time,
byte count or archive hash is claimed. No comparison with the project's other
price or membership datasets was performed. If applicable rights and scope
are independently established later, treat this as a new source-access and
reproducibility decision; absence of that evidence is not evidence of either
historical membership or a failed factor.
