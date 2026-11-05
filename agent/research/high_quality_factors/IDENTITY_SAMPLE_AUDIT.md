# SEC-evidenced public identity sample: comparison receipt

Status: **identity unverified; no price join or factor test was performed**.
This narrow sample was downloaded for identity research on 2026-11-03 China
time; it does not replace the frozen exchange-wide data contract.

## Sources and permissions

The openly advertised [Persistfolio sample](https://www.persistfolio.com/datasets/sp500-historical-security-crosswalk)
contains 934 dated identity segments for 26 securities, with an embedded
provenance table. The downloaded sample ZIP is fixed by SHA-256
`36e6fd2e72dbf593f8fad905280d75e6707d487a592b6d563cc2c0cf66b81255`
and is stored locally in `data/persistfolio_crosswalk_sample_20261030/`, which
is Git-ignored. The [website terms](https://www.persistfolio.com/terms) permit
informational and research use but restrict redistribution and systematic
copying; the [published edition license](https://www.persistfolio.com/datasets/sp500-historical-security-crosswalk/license.txt)
is framed around purchasers. The sample's separate long-term and redistribution
rights have not been established. No raw sample or substantial extract is
included in this repository or report.

The comparison source is the already frozen Johnbrick membership intervals,
SHA-256 `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.
Both sources use half-open intervals. The sampled security-id system is specific
to the publisher and is not an exchange or CRSP permanent ID.

## Findings

The sample covers 2004-09-30 through 2025-09-30, and contains one tier-A,
381 tier-B, 110 B2_FTD, 328 INFERRED and 114 C_UNRESOLVED segments. The
publisher describes A as a single observed day, B as filing-supported issuer
intervals, B2_FTD as weaker evidence and INFERRED as interpolated; C has no
accepted ticker evidence. These are publisher descriptions, not independent
certification. Every sample row says exchange listing is **not certified**.

Comparing exact, unchanged issuer ticker strings and overlapping date spans:

* 19 of the 26 sample security IDs have at least one exact label overlap with
  the membership file; seven do not. An overlap is **not** a security mapping.
* 19 of 1,742 distinct Johnbrick membership labels have such an overlap; 1,723
  have none in this small sample. Absence from a free sample is not proof that
  those source labels are wrong.
* Among 68,910 tier-B sample calendar days, 51,401 fall in an exact-label
  overlap. INFERRED days are counted and reported separately; they are never
  relabelled as filing-observed days. Full tier totals and inputs appear in
  [IDENTITY_SAMPLE_RECEIPT.json](IDENTITY_SAMPLE_RECEIPT.json).

The publisher itself says that filing symbols do not prove share-class
identity, historical trading continuity, point-in-time knowability,
corporate-action rights or a valid price join. The sample provides no full
exchange universe or 2025-10 onward, and the fixed cohort has fewer than the
30 names required for this project's cross-sectional IC diagnostic. These
facts leave the original identity, data and account gates **UNKNOWN**. The
sample does not establish that a broader licensed edition would pass them.

## Reproduce

With the retained ZIP, Johnbrick membership file, pandas and a parquet reader:

```sh
python agent/research/high_quality_factors/audit_identity_sample.py \
  --output /tmp/vibe_identity_sample_receipt.json
```

The program verifies both input hashes before parsing and again before output,
reads only the sample
CSV from the ZIP, rejects malformed or overlapping intervals and reports
aggregate counts. It does not download, normalize tickers, strip source
suffixes, claim an identity mapping or run an economic evaluation.
