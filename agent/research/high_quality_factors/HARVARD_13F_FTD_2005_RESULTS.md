# Harvard 13F vs SEC FTD 2005: retrospective identifier-text comparison

**POST_HOC_NOT_ADMITTED.** No factor signal, price, account trade or return
was calculated. This compares previously observed FTD identifier text with
historical fund filing records; it is not a security master, a listing
universe or proof of historical source availability.

The [Harvard Dataverse 13F dataset](https://doi.org/10.7910/DVN/ZRH3EU),
version 1.1, is labelled CC0 1.0 by its publisher and describes holdings
extracted from SEC filings during 1999–2017. Its documented construction used
CRSP market-cap data to select target CUSIPs and CRSP prices for cleaning. The
raw parsed holdings file has no price, PERMNO or ticker fields; we did **not**
download the publisher's separate merged file that includes CRSP fields. The
filer's CIK is the **fund manager**, not the held company's CIK. Rights in any
other source or third-party dataset are not established by this CC0 statement.

The original `scrape_parsed.parquet` was downloaded without credentials from
[Dataverse file 4023999](https://dataverse.harvard.edu/api/access/datafile/4023999?format=original).
The Git-ignored file has 271,859,768 bytes and SHA-256
`ebda5aef51d4ec747a0a337c333f7a61de12a7c1facf8d042a8244443c1743e0`;
its MD5 `182150235ec152ea40b939a6271a106b` matches the Dataverse metadata.
Its five relevant fields are CIK, CUSIP text, report date, filing date and
form type. The full file contains 48,719,087 rows. Local hashes establish the
bytes analysed, not the completeness or correctness of original SEC filings.

## Strict original-text comparison

The [protocol](HARVARD_13F_FTD_2005_PROTOCOL.md) was fixed before downloading
or inspecting the Parquet. Its targets are the **162 label×signal-date pairs**
previously shown to have a single, nine-character CUSIP text on an exact
candidate-symbol and next-session date in the SEC FTD archive. That archive is
a later SEC extract with unknown historical release timing; the observation
must not be treated as known at the earlier signal close.

Scanning the entire Harvard Parquet with exact case-sensitive nine-character
text equality yielded **0 pairs with a prior filing, 162 without one**. The
[original receipt](HARVARD_13F_FTD_2005_RECEIPT.json) is retained unchanged.
Subsequent inspection found that all **4,699,027 Harvard records filed during
2004–2005** use eight-character identifier text. These are rows, not unique
securities. The [publisher's parsing code](https://dataverse.harvard.edu/api/access/datafile/4023993?format=original)
matches a target identifier in a filing with an optional following digit; this
does not authenticate what any particular original filing contained. The
strict zero is therefore a format-comparison result, not a finding that the
underlying holdings did not exist.

## Separately recorded post-hoc prefix sensitivity

After observing the strict zero and the field lengths, we fixed the separate
[eight-character addendum](HARVARD_13F_FTD_2005_PREFIX_ADDENDUM.md). It
compares the first eight characters of each FTD literal to the Harvard field,
without constructing or validating a check digit, and requires filing date
strictly before the signal date and report date no later than filing date.

| Observations among the existing 162 label×signal-date pairs | Count |
| --- | ---: |
| At least one earlier 13F filing with matching eight-character text | 162 |
| No earlier prefix match | 0 |
| Eight-character prefixes linked to multiple distinct nine-character FTD texts within these 162 observations | 0 |

The [sensitivity receipt](HARVARD_13F_FTD_2005_PREFIX_RECEIPT.json) keeps the
12 monthly counts. The zero collision count concerns **only these 162 target
observations**, not the universe of all securities or filings. A prefix match
does not prove that a ticker, issuer, share class or historical vendor price is
the same security; the FTD identifier itself is observed on the *next* session
in a retrospectively published source. The CUSIP text may be incorrect,
filings may be incomplete, amended or revised, and neither file establishes
the source vintage actually available at each 2005 decision. The earlier strict
zero remains the primary result, and this sensitivity is not used to alter
factor parameters, admission rules or candidate selection.

An independent verifier reconstructs the targets from the original FTD ZIPs
and checks each signal against the **minimum prior filing date** by exact
prefix, rather than the production comparison's list-of-filings approach; it
reproduced 162/162. It independently checks the prefix-match aggregate and
monthly counts, **not** the collision counts or source identity. The diagnostic
and verifier both check pinned inputs before and after scanning. Ten synthetic
tests pass, covering strict date boundaries, malformed data, duplicates, exact
text and prefix collisions. The research and economic gates remain UNKNOWN.

## Reproduce

With the ignored Harvard Parquet, original SEC ZIPs and frozen inputs retained,
using the Python research environment from the main README:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.harvard_13f_ftd_2005 > /tmp/harvard_13f_strict.json
cmp /tmp/harvard_13f_strict.json agent/research/high_quality_factors/HARVARD_13F_FTD_2005_RECEIPT.json
PYTHONPATH=agent python -m research.high_quality_factors.harvard_13f_ftd_2005_prefix > /tmp/harvard_13f_prefix.json
cmp /tmp/harvard_13f_prefix.json agent/research/high_quality_factors/HARVARD_13F_FTD_2005_PREFIX_RECEIPT.json
PYTHONPATH=agent python -m research.high_quality_factors.harvard_13f_ftd_2005_prefix_verify
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest \
  agent/research/high_quality_factors/test_harvard_13f_ftd_2005.py \
  agent/research/high_quality_factors/test_harvard_13f_ftd_2005_prefix.py -q --import-mode=importlib
```
