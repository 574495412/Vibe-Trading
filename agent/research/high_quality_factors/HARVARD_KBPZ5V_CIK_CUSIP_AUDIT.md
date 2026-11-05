# Harvard 2019 CIK–CUSIP supplement: source and scope audit

**POST_HOC_LEADS_ONLY; NOT_ADMITTED.** The authors' [Harvard Dataverse
dataset](https://doi.org/10.7910/DVN/KBPZ5V), version 1.0, identifies its
license as CC0 1.0. It describes a historical state-of-incorporation dataset
through summer 2019 and a separate CIK–CUSIP supplement for firms lacking a
CIK in CRSP/Compustat. That description does **not** say the supplement is a
complete security master. No market prices, trades, factor signals or returns
were calculated here. The dataset's license statement does not independently
establish rights in other vendors' data.

On 2026-11-03 Asia/Shanghai, the supplement's original Stata file was obtained
without credentials from [Dataverse datafile 3651651, original
format](https://dataverse.harvard.edu/api/access/datafile/3651651?format=original).
The Git-ignored local file is
`data/harvard_kbpz5v_2019/CIK_CUSIP_crosswalk.dta`, 23,049 bytes, SHA-256
`f81ccda2b9df6fcaa8d62bd9354fa7dad4048daba8fa720e60d3d41abc3831bb`.
Its MD5 `4a1f823319a7b677ea90a426ed52e5c1` matches the Dataverse metadata.
The metadata states that this file is the crosswalk for firms lacking a CIK
in CRSP/Compustat. A separately supplied Dataverse-converted TSV was also
downloaded but is **not** used for the comparison; it has 19,652 bytes and
SHA-256 `63254f8a4123595aa1d70647f828a52a5d29fa53816825426b8514810532bd20`.
The publisher's original-file MD5 should not be compared to transformed TSV
bytes. Hash matches identify bytes, not the historical truth of every row.

## Observed scope

The original file contains 347 rows with fields `gvkey`, `cusip`, `tic`,
`conm`, `cik`; 347 distinct GVKEYs, ticker strings and CUSIP strings; and 339
distinct CIKs. Seven CIKs appear in more than one row. The original `cusip`
strings have lengths 7 (7 rows), 8 (29) and 9 (311). The observed file has no
effective-from, effective-to, source-publication or historical known-at
columns. A short CUSIP is preserved exactly: no leading-zero padding,
check-digit construction or claim that it is a valid security ID is applied.
There are 164 ticker strings containing a period; these are preserved as
given and not automatically normalized or interpreted as security classes.

As an **exploratory post-hoc** coverage check, this file's exact `tic` strings
were compared with the `candidate` strings in the already frozen 713-row
2005 HF/CMU label-date diagnostic,
`data/hf_cmu_candidate/pairs.json`, SHA-256
`0f0bce846d18765c553dc4341004cd1c604ea18ffc69623ba7c34cb41303414b`.
There are 123 distinct candidate text labels. Exactly 13 of the 713 label ×
date observations have ticker text appearing in the supplement, representing
two distinct candidate labels (`NVLS`, `SGP`). No punctuation stripping,
renaming, leading-zero correction, issuer mapping, price substitution or
propagation of an observation across time was performed. This is neither a
coverage estimate of all US securities nor evidence that an exact text match
refers to the same security, share class, date, historical publication or
settlement. A match can be reused across multiple dates; 13 is **not** a
count of securities.

The supplement cannot establish point-in-time eligibility, delisting cash
or payment availability, execution prices, or the frozen 2004–2025 full-US
universe. Absence from the table is not evidence of absence from the market.
No input is admitted and the research and economic gates remain UNKNOWN.

## Reproduce the local count

From the repository root, with pandas installed and the two fixed files present:

```sh
shasum -a 256 agent/research/high_quality_factors/data/harvard_kbpz5v_2019/CIK_CUSIP_crosswalk.dta agent/research/high_quality_factors/data/hf_cmu_candidate/pairs.json
python - <<'PY'
import json
import pandas as pd
p = 'agent/research/high_quality_factors/data/harvard_kbpz5v_2019/CIK_CUSIP_crosswalk.dta'
t = 'agent/research/high_quality_factors/data/hf_cmu_candidate/pairs.json'
d = pd.read_stata(p, convert_categoricals=False)
targets = json.load(open(t))
assert list(d.columns) == ['gvkey', 'cusip', 'tic', 'conm', 'cik']
tickers = set(d['tic'])
labels = {row['candidate'] for row in targets}
print('rows', len(d), 'unique_cik', d.cik.nunique())
print('literal_cusip_lengths', d.cusip.str.len().value_counts().sort_index().to_dict())
print('exact_pairs', sum(row['candidate'] in tickers for row in targets),
      'exact_labels', len(labels & tickers), 'target_pairs', len(targets))
PY
```
