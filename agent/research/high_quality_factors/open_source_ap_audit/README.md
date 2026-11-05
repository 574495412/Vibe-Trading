# OpenSourceAP stock-level momentum reference: source and data audit

**Status: REFERENCE DATA DOWNLOADED; NOT ADMITTED to the frozen 252/21-bar
experiment or account replay.** This audit inspects only provenance, schema,
date coverage, missingness and keys. It does not calculate factor IC, signal
performance, portfolio returns, or trading results.

## Source, release and rights

Chen, Andrew Y. and Tom Zimmermann, *Open Source Cross-Sectional Asset
Pricing*, Critical Finance Review 11(2), 207–264 (2022),
[paper](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3604626).
The authors' [data page](https://www.openassetpricing.com/data/) points to
[the official dataset](https://huggingface.co/datasets/OpenSourceAP/CrossSection)
and says no account is needed. Its pinned [dataset README](https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40/README.md)
states the **data** are CC BY 4.0 and asks users to cite the paper. Give
attribution and indicate modifications when distributing the projection.
The separate upstream **code** license is GPL-2.0; the data license is not an
assertion that the CRSP source records are open. Price, Size and STreversal
are explicitly withheld and require a separate WRDS subscription.

The data release is 2026.10. The exact Hugging Face dataset revision is
`ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40`. The dataset's
[release notes](https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40/Release%20Notes%202026.10.md)
and author data page identify code release v2.1.0; its tag resolves to Git
commit `9f053398c4995651d822e90d81526d0644c6f3e5`. The current release uses
CRSP CIZ and has revisions; do not silently combine it with an older FIZ
vintage or treat the latest snapshot as proof that its values were available
and unchanged in historical real time.

## Download and coverage

We used fsspec HTTP ranges and PyArrow to read all row groups of the pinned
[1,934,347,395-byte source Parquet](https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40/Firm%20Level%20Characteristics/Predictors.parquet),
selecting exactly `permno`, `yyyymm` and `Mom12m`. The result is a
**locally generated projection**, not the original file:

- `../data/open_source_ap/Mom12m_projection.parquet`: 37,619,802 bytes;
  SHA-256 `f3accaff4b32d05de76662249f550784b42038dd46c18c721d2ccb146666b8bb`.
- The full original file was **not downloaded or hashed locally**. Its server
  reports the linked SHA-256
  `8ed1aae86e820bfe0233dcc49d8bee057e087c64afabd3a15dbe016d96171edd`;
  this is an unverified server assertion, not a local source-file checksum.
- 5,544,521 rows, all unique (`permno`, `yyyymm`) keys; zero null keys.
  `Mom12m` is null on 1,757,088 rows; zero additional nonfinite entries.
- All months 2004-01 through 2025-12 have at least one finite `Mom12m`.
  Finite observations span 1926-11 through 2025-12. The *whole wide panel's*
  row keys extend through 2027-11 because it includes other characteristics;
  this does **not** mean momentum extends past 2025-12. Coverage counts by
  year and full source schema are in the JSON receipts. Presence of a month
  does not establish complete securities or unbiased point-in-time coverage.

`receipt.json` records retrieval times, pinned URL, full schema, projected
file hash, document hashes, row counts, and runtime versions.
`projection_validation.json` independently reopens and hashes the downloaded
projection and checks duplicates, finite values and month coverage. Data,
upstream documents and the isolated Python environment are under the existing
ignored `../data/` directory and will not be included in a normal Git commit.
At the time of download this filesystem had about 135 GiB free.

## Meaning and restrictions

The [official FAQ](https://www.openassetpricing.com/faq/) defines `yyyymm` as
an end-of-month signal available to trade by that month end; it is not a
per-day timestamp. The pinned
[Mom12m source](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/Mom12m.py)
compounds lagged monthly returns over t-11 through t-1 and replaces missing
returns on observed input rows with zero before lagging. That is a different
calculation and missingness rule from the frozen 252/21-session adjusted-close
proxy and its explicit endpoint-availability rules. It must not be substituted
for that candidate or presented as the same factor. The source code file
SHA-256 is `54c62d541d5583ba5cf22ce056385a6aa4fa4e05ced0fc90b578e90cb73897b2`.

The selected projection has no ticker, identity interval, historical membership,
raw stock return, adjusted/unadjusted price, execution quote, delisting payout
or merger terms. The 211-column upstream panel is documented as a predictor
panel; it has no standalone daily stock price or return columns in its schema,
although some predictor fields are themselves constructed from returns.
A PERMNO by itself is not a verified ticker-to-security map. Therefore the
projection does not resolve the existing identity, delisting, tradability, or
accounting gates. The release has later revisions, so its historical timestamps
alone are not contemporaneous-vintage evidence. No date-coverage claim above
establishes investability or reproducible performance.

## Reproduce

From repository root, create an isolated environment under the ignored data
directory and use the locked versions. Download the three source documents
first because the audit includes their local hashes:

```sh
D=agent/research/high_quality_factors/data/open_source_ap
A=agent/research/high_quality_factors/open_source_ap_audit
R=ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40
mkdir -p "$D"
python3 -m venv "$D/.venv"
"$D/.venv/bin/pip" install -r "$A/requirements.txt"
curl -fL "https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/$R/SignalDoc.csv" -o "$D/SignalDoc.csv"
curl -fL "https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/$R/README.md" -o "$D/DATASET_README.md"
curl -fL "https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/$R/Release%20Notes%202026.10.md" -o "$D/RELEASE_NOTES.md"
"$D/.venv/bin/python" "$A/download_and_audit.py"
"$D/.venv/bin/python" "$A/validate_projection.py"
```

The download script streams all 56 remote row groups, writes a temporary
partial file, verifies the row count and only then renames it to the final
projection. It needs network access and HTTP range support. Local Parquet
serialization is version-dependent; the locked software versions permit
reproducing this receipt, but compare source revision, schema and content as
well as bytes if using a different environment. Rerunning regenerates the
local projection and receipts.
