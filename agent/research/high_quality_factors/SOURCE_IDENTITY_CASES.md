# Source-label and event spot checks

These are targeted data-quality examples selected for investigation, not a
representative error rate, a factor test, an identity repair or an account
replay. The script reads the already frozen source files and checks hashes
before and after reading. It records row existence and positivity, not price
returns. See [the machine-readable receipt](SOURCE_IDENTITY_CASES_RECEIPT.json).

* **META / FB.** [Meta's SEC-filed 2022 announcement](https://www.sec.gov/Archives/edgar/data/1326801/000132680122000070/may312022-exhibit991.htm)
  states its Class A ticker changed from FB to META on 2022-06-09, with CUSIP
  unchanged. The downloaded package has a `META` membership and price row on
  June 8 and June 9, and no `FB` membership or price row on those dates. This
  is consistent with a retrospectively normalized source label; it is not
  evidence that `META` was the literal tradable ticker on June 8, nor does
  the issuer disclosure alone certify the package's full historical price
  mapping. Do not join labels to trading symbols without a dated crosswalk.
* **TWTR.** The [NYSE notice filed with the SEC](https://www.sec.gov/Archives/edgar/data/876661/000087666122000890/ruleprovisionnotice.htm)
  says the Twitter merger became effective on 2022-10-27, common stock was
  exchanged for $54.20 subject to stated conditions, and trading was suspended
  before the 2022-10-28 open. The downloaded source interval still marks
  `TWTR` as a member on October 28 and 31 but supplies no price row on either
  date. No vendor no-trade flag is recorded for those two dates. A membership
  record is not a fill, and absence of a flag is not permission to trade.
  The filing does not verify an individual account's cash-availability time;
  do not fabricate that timestamp from the merger date.
* **LEHMQ-201203.** [Lehman's SEC filing](https://www.sec.gov/Archives/edgar/data/806085/000110465908059900/a08-22764_68k.htm)
  reports that NYSE Regulation announced the NYSE suspension on 2008-09-17.
  The dataset's named interval
  is active on September 16 but not September 17 under its `[start,end)`
  convention; a source price row exists on both dates, with no open value in
  either selected row. These observations do not establish a same-day fill,
  the exact index-removal effective time, cash recovery or a security-level
  price identity. Different dates can describe different events.

Reproduce with pandas and pyarrow, using the 12 locally retained source files:

```sh
python agent/research/high_quality_factors/source_identity_cases.py \
  --output /tmp/source_identity_cases.json
```

No raw vendor data are redistributed. A matching file hash proves byte identity,
not the publisher's historical information timing or economic validity.
