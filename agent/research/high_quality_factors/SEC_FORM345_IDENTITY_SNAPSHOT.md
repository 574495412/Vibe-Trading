# SEC Form 3/4/5 issuer observations: a one-quarter identity audit

**Status: UNVERIFIED_ISSUER_LEADS_ONLY.** This is a source and coverage audit,
not a factor test, a reconstructed security master or an admitted data input.
The frozen S&P signal diagnostic and original cash-account gate remain UNKNOWN.

## Sources and scope

The SEC [describes its insider transactions data](https://www.sec.gov/files/insider_transactions_readme.pdf)
as quarterly flattened extracts of filed Forms 3, 4 and 5, beginning in 2006.
`SUBMISSION.tsv` includes the issuer's reported CIK and trading symbol, filing
accession and filing date. This starts after the 2004 warm-up and 2005 signals;
coverage in any period is contingent on actual filings. The SEC cautions the
extract is not a substitute for the source filings and may have errors.

We downloaded the file labelled 2022Q1 from a third-party
[GitHub mirror pinned to commit `4f25f3c8307d642a3801a7ce2b5a5a2f6fc8c772`](https://github.com/fakabbir/SEC-EDGAR-filings-dataset/tree/4f25f3c8307d642a3801a7ce2b5a5a2f6fc8c772).
The ZIP is 14,253,893 bytes, SHA-256
`bc733530b3360ec59b624041043a4b50619feba4cd8a13aea441d171d6d2c2c5`,
stored only in ignored `data/sec_form345_identity/`. The SEC direct 2022Q2 URL
returned HTTP 403 in this environment. We did **not** obtain the 2022Q1 file
from SEC directly, nor verify the mirror's bytes against an official hash:
its publisher's description of provenance remains a claim. ZIP member metadata
shows August 2022 file dates; it does not prove when any version of this extract
was published. The archive contains 71,395 submission rows.

The counterpart is the already downloaded S&P membership interval file,
SHA-256 `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.
We inspect exactly one 2022-03-31 snapshot, with source intervals `[start,end)`.
For each active source label, match **only** identical ticker text (after
trimming whitespace) to 2022Q1 filings dated *strictly before* March 31. CIKs
are numerical strings left-padded to 10 digits, retaining distinct IDs. No
issuer mapping is propagated across days, no ticker or price is rewritten, and
all unresolved/multiple mappings are retained in the receipt.

## Result

| Classification for 505 active S&P source labels | Count |
| --- | ---: |
| Exactly one distinct CIK in earlier same-quarter matching filings | 472 |
| Multiple distinct CIKs | 3 |
| No exact matching filing | 30 |

The three multiple-CIK cases are `A`, `DLR`, and `PM`; the reported issuer
names and all distinct CIKs are in
[SEC_FORM345_IDENTITY_SNAPSHOT_RECEIPT.json](SEC_FORM345_IDENTITY_SNAPSHOT_RECEIPT.json).
For example, `A` matches filings naming both Agilent Technologies and Affinity
Bancshares. This demonstrates a conflict in the matched input; it does not
establish which issuer, if any, the vendor price series actually represents.
A fourth apparent conflict for `HSY` vanishes after padding the same numerical
CIK with leading zeros. The receipt retains the complete unmatched list; an
unmatched ticker is unknown, not a proven source error.

An instructive unmatched label is `META`, while this quarterly filing extract
contains `FB`. The previously audited SEC issuer announcement says the FB to
META change became effective 2022-06-09; the S&P package retrospectively uses
META before that date. This supports the already-recorded renaming concern,
not an automatic join between filings and prices.

The filing date is not an intraday acceptance timestamp. Even with the
conservative strictly-earlier-date rule, neither the extracted release's
historical availability nor the precise contents of the original filing have
been independently verified here. One CIK denotes an issuer, not an individual
share class; matching CIK/ticker does not prove continuous identity, security
mapping, index membership, tradability, prices or outcomes. A missing filing
is not evidence that a security did not exist. A quarterly subset, plus the
source's later renamings and multi-CIK cases, cannot resolve the 252/21 factor's
full 2004–2025 endpoints or admit the frozen 2005–2025 diagnostic.

## Reproduce

With Git, Python, pandas and PyArrow installed, from the repository root:

```sh
mkdir -p agent/research/high_quality_factors/data/sec_form345_identity
git clone --filter=blob:none --no-checkout https://github.com/fakabbir/SEC-EDGAR-filings-dataset.git /tmp/vibe_sec_identity_mirror
git -C /tmp/vibe_sec_identity_mirror show 4f25f3c8307d642a3801a7ce2b5a5a2f6fc8c772:data/2022q1_form345.zip > agent/research/high_quality_factors/data/sec_form345_identity/2022q1_form345_mirror.zip
PYTHONPATH=agent python agent/research/high_quality_factors/sec_form345_identity_snapshot.py /tmp/sec-form345-identity.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_sec_form345_identity_snapshot.py -q --import-mode=importlib
```

The script verifies the archive and membership SHA-256 both before and after
reading, rejects duplicate active source labels and duplicate/missing filing
keys, uses strict date and exact-symbol matching, and emits the full source
label classification. Run `cmp /tmp/sec-form345-identity.json
agent/research/high_quality_factors/SEC_FORM345_IDENTITY_SNAPSHOT_RECEIPT.json`
to check the existing receipt. Hashes establish bytes, not source authenticity.
