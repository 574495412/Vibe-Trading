# Public stock-return leads checked on 2026-11-03

This is a source and access check, not a factor test. No return values or
economic results were calculated. It supplements, rather than changes, the
frozen data admission rules and the earlier `PERMNO_RETURN_SOURCE_AUDIT.md`.

## WRDS CRSP demo: fixed display, not an open query endpoint

The public [CRSP demo form](https://wrds-www.wharton.upenn.edu/demo/crsp/form/)
offers date, ticker and variable controls, but its submit control links to a
fixed [sample result summary](https://wrds-www.wharton.upenn.edu/demo/crsp/result/).
The latter explicitly says that the result does not reflect the selections on
the form. The [WRDS sample-data page](https://wrds-www.wharton.upenn.edu/pages/about/demo-wrds/)
says the full data are available to database subscribers. Consequently, the
form's displayed 1925–2016 date range is not evidence that the public may
extract arbitrary records over that range.

The result summary describes a 2006 query for four tickers and 48 observations;
the actual [displayed example data](https://wrds-www.wharton.upenn.edu/demo/crsp/data/)
contains 24 rows: 12 each for Microsoft PERMNO 10107 and IBM PERMNO 12490.
The columns include month-end price and the value-weighted *market* return,
but not the individual stock's holding-period return or dividend amount.
That page is useful for illustrating two historical identifier/price records,
but cannot supply an arbitrary monthly return panel, delisting payments, or
the frozen account's daily execution inputs. The result page says extract use
must comply with WRDS terms and may be subject to institution-specific data
licensing; the linked terms page required login when checked. No permission to
reuse or redistribute a larger CRSP dataset is inferred from the sample.

## CRAN Ecdat: a small historical educational sample

The [CRAN Ecdat documentation](https://archive.linux.duke.edu/cran/web/packages/Ecdat/refman/Ecdat.html)
describes `CRSPmon`: 360 monthly observations in 1969–1998, with returns for
General Electric (PERMNO 12060), IBM (12490), and Mobil (15966), plus the
CRSP market index. The [package DESCRIPTION](https://github.com/cran/Ecdat/blob/master/DESCRIPTION)
declares `GPL (>= 2)` for the package and the dataset documentation identifies
CRSP as source. The publisher's underlying data rights for independent reuse
were not verified: the package-level license alone does not establish them.

These three time series could illustrate a PERMNO-based educational join if
appropriate rights were confirmed, but they end before the frozen 2005–2025
research window and fall below the prespecified 30-pair monthly diagnostic
minimum. They do not resolve the point-in-time market universe, execution,
corporate-action, or delisting gates. We did not download the observations,
join them to signals, or compute returns or ICs.

Neither lead is an admitted replacement for the original exchange-wide
dataset. This limited search does not prove that no other public source exists.
