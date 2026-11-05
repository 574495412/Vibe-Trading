# Identity and corporate-action supplements, 2026-11-04

Downloaded **one pinned GitHub data package, 48 small Azure files and one Nasdaq
notice**. These are retained source supplements, not admitted account inputs.
No price panel, factor score, historical selection or return result was changed.

## What is on disk

| Source | Actual download and profile | What it helps with |
| --- | --- | --- |
| [pitindex](https://github.com/arielNacamulli/pitindex/tree/2df030e5c9be7c83cf4b28c3d8597d74d274757e) | Commit `2df030e5c9be7c83cf4b28c3d8597d74d274757e`; 199,742-byte ZIP; SHA-256 `6ee545d8c650c1787d3e38f0f509198a156c9f007a6c47e0585319130be0a6c8`; CRC verified | Historical index-event and ticker-rename leads |
| [Financial Data Project in Azure](https://github.com/cheukhin1024/Financial-Data-Project-in-Azure/tree/abe3776d3cdd3b6a193069726d843245e1afa88a) | 48 files / 232,981 bytes: 33 dividend files (1,307 rows), 13 split files (18 rows), two index-change files | Additional company-action candidates for missing-price labels |
| [Nasdaq CTXS corporate-action notice](https://www.nasdaqtrader.com/TraderNews.aspx?id=eca2022-262) | Original HTML, 60,636 bytes; SHA-256 `9adb78292a2cf337f8dd771994bc868a66555d862637d46b96db4138b654e8b8` | Explains why the old CTXS common shares have no October 3, 2022 open |

The full Azure inventory includes 2,272 dividend and 1,143 split files. The
download was targeted to **all 190 labels / 5,383 pairs** in the new missing-open
inventory. Stripping only a trailing `-YYYYMM` gives 189 search strings; this is
a filename search operation, not a verified ticker crosswalk. The 48-file
manifest records exact URLs, SHA-256, response ETag/Last-Modified where fetched,
and local reuse. The initial 130-candidate subset receipt is preserved separately
so its original HTTP metadata and the extension of scope remain inspectable.

The 1,325 action rows have two columns, positive finite values, no duplicate
literal rows and no duplicate dates within their respective files. Observed
dates span 1995-08-15 through 2022-05-03. Dividend dates use both `MM/DD/YY` and
ISO formats; the parser accepts those two explicit formats and retains per-file
format counts. The meaning of each supplier date, whether amounts are raw or
adjusted, the split-ratio direction, publication time and actual payment time
remain unverified. These files do not fill 2023–2025 action history.

## Important findings

`pitindex` contains 1,032 S&P 500, 1,564 S&P 400 and 920 S&P 600 change rows,
36 curated rename rows, four manual events, plus seeds and current rosters.
The package build metadata says 2026-09-07; it is not a fresh November roster.
The package metadata also differs from README coverage claims: its S&P 500
seed starts 2004-12-30 and S&P 600 starts 2021-03-31. Current-roster CIK/sector
fields must not be projected into the past. Curated renames include mergers
and a retrospective bootstrap correction, so they cannot be used as automatic
security-continuity mappings. The source is derived partly from the same
fja05680/Wikipedia material already inspected, and is not independent
confirmation of that history. No permanent security ID, original knowledge-time
stream or complete all-market membership is supplied.

The exact-name Azure search also retrieves histories well after some old labels
ceased trading. That is a reason to verify issuer and share-class continuity
before using any record. For example, a current `BR` dividend file begins in
2007 while its separate split file contains a 2004 entry. These are different
source assertions and were not joined into one historical security.

The four OOS gaps now have an explicit documentary explanation in
[oos_event_gaps.csv](oos_event_gaps.csv) and the fuller
[oos_event_gap_classification.json](oos_event_gap_classification.json):

| Old label / absent open | Documentary finding | Remaining uncertainty |
| --- | --- | --- |
| INFO-202203 / 2022-03-01 | [SEC 8-K](https://www.sec.gov/Archives/edgar/data/1598014/000119312522056012/d315930d8k.htm): merger completed February 28, consideration 0.2838 SPGI shares plus applicable fractional-share cash | Vendor label binding, source availability timestamp and actual delivery |
| CTXS / 2022-10-03 | [Nasdaq](https://www.nasdaqtrader.com/TraderNews.aspx?id=eca2022-262): last trade September 29, September 30 halted, October 3 suspended; USD 104 cash consideration | Notice revision/publication timing and actual cash availability |
| DRE / 2022-10-03 | [OCC memo 51115](https://infomemo.theocc.com/infomemos?number=51115): merger completed before the October 3 open; 0.475 PLD shares plus applicable fractional-share cash | Vendor label binding and stock-account delivery; OCC describes options |
| TWTR / 2022-11-01 | [SEC 8-K](https://www.sec.gov/Archives/edgar/data/1418091/000119312522272772/d411753d8k.htm) reports October 27 share cancellation into USD 54.20 cash; [OCC memo 51250](https://infomemo.theocc.com/infomemos?number=51250) confirms completion before October 28 open | Vendor label binding and actual cash availability |

Only CTXS's complete original document was downloaded. The SEC/OCC facts were
read with the web tool; direct original-file requests returned HTTP 403, and
the failures are retained. The JSON does not invent original document hashes
or complete local copies. These explanations support leaving those old-share
prices absent; **zero executable opens were filled**. Effective dates and
merger consideration alone do not establish an executable account event.

## Other GitHub lead and rights

[US Markets TimeMachine](https://github.com/supermodo/us-markets-timemachine/tree/65aa0ba365eab7fd343ea2c2bcc941edc7d23433)
was inspected at commit `65aa0ba365eab7fd343ea2c2bcc941edc7d23433`. Its
security-directory and SEC ticker snapshots begin in May 2026, outside the
frozen 2004–2025 window. Its older archives are regulatory threshold/pilot
lists and short-sale restrictions, not a complete security master or an
all-trading-halt history. The large archive transfer was stopped after it had
not produced a completed local file; it is **not counted as downloaded**.

`pitindex` has an MIT repository license, but the underlying Wikipedia and
index-source terms remain relevant. TimeMachine explicitly limits MIT to code
and preserves Nasdaq data terms separately. The Azure repository's public
access claim does not establish a transferable FirstRate data license. The
[FirstRate license](https://firstratedata.com/about/license) does not establish
the third-party mirror's redistribution entitlement. All original source bytes
here are Git-ignored and were not republished. The saved files are evidence for
local source evaluation, with no claim that they qualify for broader use.

## Reproduce the local inspection

```sh
python3 agent/research/high_quality_factors/public_backfill_20261104/identity_sources/profile_identity.py
```

[profile_receipt.json](profile_receipt.json) records counts, columns, ranges,
format checks and hashes. [azure_actions_manifest.json](azure_actions_manifest.json)
records the complete-target download selection;
[download_manifest.json](download_manifest.json) and
[additional_events_manifest.json](additional_events_manifest.json) preserve
successful and failed original-document requests. No remote repository code
was executed and no credentials were used.
