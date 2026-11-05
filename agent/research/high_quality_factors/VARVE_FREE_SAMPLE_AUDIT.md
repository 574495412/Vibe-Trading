# Varve free sample: downloaded data and admission limits

**NOT_ADMITTED.** On 2026-11-02 around 20:22 UTC, the provider's [free sample](https://varvedata.com/data) was downloaded without an account from `https://varvedata.com/downloads/varve_data_free_sample.zip` into the Git-ignored directory `data/varve_free_sample_20261103/`. The HTTP response was 200, the file was 1,055,806 bytes, and its SHA-256 was `492bf906592002cd0a642056acd83ebcacd96ba19ec90315f9c54ce71c6f2aeb`. ZIP CRC verification passed for all members. The sample archive contains 17 members and no manifest; this locally calculated hash identifies the bytes acquired, not a publisher signature, historical vintage or proof of accuracy.

The provider's [terms](https://varvedata.com/terms.html), effective 2026-10-14, state the free sample can be used under the same terms as paid data: research, analysis, models and backtests are permitted, as are published findings and small excerpts; redistribution of the raw dataset or substantial lightly transformed extracts is not permitted. The archive remains local and ignored by Git. This note reports aggregate counts and one example, not the underlying data. The provider's software's MIT license should not be conflated with the data license.

## What was actually in this archive

The archive has CSV samples for quarterly, annual, companies, ticker history, company names and company lineage; seven-day EDGAR event CSVs; a corporate-action split sample; a 90-day listing-event sample; and documentation. There are **no stock OHLCV prices or account settlement ledgers**.

| Sample file | Observed rows | Scope in this downloaded archive |
| --- | ---: | --- |
| `varve_fundamentals_companies_sample.csv` | 27 | 27 CIKs, 25 distinct provider company identifiers |
| `varve_fundamentals_ticker_history_sample.csv` | 66 | 25 provider company identifiers; `valid_from` ranges 2006-01-03 to 2026-09-08 |
| `varve_corporate_actions_splits_sample.csv` | 14 | 10 provider company identifiers; 13 ex-dates in 2004–2025; all 14 labeled high confidence by the provider |
| `varve_corporate_actions_listing_events_last90days.csv` | 1,306 | filing dates 2026-08-03 through 2026-10-30, outside the frozen 2004–2025 research window |

The split columns include `announced`, `record_date`, `payable_date`, `effective_date`, `ex_date`, `ex_date_source`, `confidence`, `announce_accession` and `first_restating_accession`. The ticker-history columns include issuer CIK, provider company ID, ticker, security type and title, validity dates and source fields. A provider's company-level ID and ticker intervals do not by themselves establish a permanent security-level ID, correct share class, complete historical common-stock universe or the exact intraday availability of each assertion. The 25-company sample is not a basis for making population-level coverage claims.

The provider's [corporate-action methodology](https://varvedata.com/downloads/methodology_corporate_actions.pdf) says split collection starts in 2009; it also reports incomplete split recall and inferred dates in part of its test sample. Those figures are provider-reported, not independently replicated here. SEC filing acceptance, supplier processing, publication and revisions are distinct times. A date-only announcement field cannot establish that information was available at a 16:00 signal close.

## One example checked against the underlying filing

The sample's Apple 2014 split record identifies a 7-for-1 split, 2014-06-02 record date and 2014-06-09 first split-adjusted trading day, with accession `0001193125-14-154883`. Apple's [SEC-filed exhibit](https://www.sec.gov/Archives/edgar/data/320193/000119312514154883/d715379dex991.htm) states the same ratio and dates. The [SEC index](https://www.sec.gov/Archives/edgar/data/320193/000119312514154883/0001193125-14-154883-index.html) shows acceptance at `2014-04-23 16:33:38`; the index does not label its time zone, and acceptance is not proof of the first public dissemination timestamp. No intraday `known_at` is inferred from the date-only sample.

This comparison checks the extraction of a single cited source, **not** two independent event sources: the supplier explicitly derives its record from SEC filings. One correct example does not establish population coverage, security mapping, payment time or execution prices. No candidate signal, trade or return was calculated from this data.

## Reproduction

From the repository root, use Python's standard library; no extraction or redistribution is required:

```sh
shasum -a 256 agent/research/high_quality_factors/data/varve_free_sample_20261103/varve_data_free_sample.zip
python3 - <<'PY'
import csv, io, zipfile
p = 'agent/research/high_quality_factors/data/varve_free_sample_20261103/varve_data_free_sample.zip'
with zipfile.ZipFile(p) as z:
    assert z.testzip() is None
    print('members', len(z.namelist()))
    for name in ('varve_fundamentals_companies_sample.csv',
                 'varve_fundamentals_ticker_history_sample.csv',
                 'varve_corporate_actions_splits_sample.csv',
                 'varve_corporate_actions_listing_events_last90days.csv'):
        with z.open(name) as f:
            rows = list(csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig', newline='')))
        print(name, 'rows', len(rows), 'company_ids', len({r['varve_id'] for r in rows if r.get('varve_id')}))
PY
```

This sample is useful for developing and manually checking source adapters. It cannot supply the all-US stock universe, historical executable opens/closes, all corporate actions, cash availability or a point-in-time historical revision stream required by the frozen account. The research and economic gate remains **UNKNOWN**.
