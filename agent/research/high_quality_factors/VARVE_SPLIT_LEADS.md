# Varve split sample: hash-pinned source inspection

Status: **NOT_ADMITTED**. `varve_split_leads.py` reads the locally downloaded
Varve sample ZIP without extraction, checks its pinned SHA-256, member names,
decompressed size, every member's CRC and required split CSV fields, then
validates the vendor's positive split ratio and factor. Its CLI prints only an
aggregate receipt; it does not copy or publish supplier rows. Use of the source
is subject to [Varve's terms](https://varvedata.com/terms.html); an open-source
code license is not a market-data license.

The parser returns local in-memory supplier claims with the CIK and the
provider **company** ID and ticker label kept distinct. It does not manufacture
permanent security IDs, convert the date-only announcement to an intraday
`known_at`, use a claimed payable date as account-available cash, or turn
claims into replay `CorporateAction` objects. It preserves the supplier's
ex-date source (including inferred dates) and reports same-company, same-date
groups without merging records. Confidence labels are supplier claims.

The code does not verify the source's complete historical event coverage,
security mapping, source vintage, actual dissemination time or provider's
first publication. The source may restate claims after the event. A checksum
identifies local bytes; it does not certify the publisher or the accuracy of
the data. The 25-company sample contains no OHLCV or historical settlement
ledger and cannot satisfy the frozen all-US factor or account contract. See
[the original sample audit](VARVE_FREE_SAMPLE_AUDIT.md) for scope, rights,
download receipt and one SEC disclosure comparison.

From the repository root, with the pinned Git-ignored sample in place:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.varve_split_leads \
  agent/research/high_quality_factors/data/varve_free_sample_20261103/varve_data_free_sample.zip
```

The pinned local snapshot returns 14 split claims, 10 provider company IDs,
13 ex-dates in 2004–2025 and two ex-dates marked as derived from a payable
date. These counts are neither a completeness estimate nor account results.
The optional `--sha256` parameter permits inspection of another explicit ZIP;
caller-supplied hashes are integrity checks and do not authenticate origin.

Tests use invented ZIPs for ratio direction, unknown timestamps and security
identity, checksum and CRC failure, duplicate archive members, malformed
fields and conflicting issuer/date labels. The optional real-sample test is
skipped if the Git-ignored file is unavailable:

```sh
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest \
  agent/research/high_quality_factors/test_varve_split_leads.py -q --import-mode=importlib
```
