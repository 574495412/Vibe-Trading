# Post-hoc SEC URL / filer duplicate sensitivity

This protocol was written on 2026-11-03 **after** the primary frozen audit
returned 713/713 `NONE` under a rule that treated any differing metadata as a
conflict. It is a separately labeled post-hoc source-quality sensitivity,
not the primary preregistered result, a security crosswalk, or an economic
test. The primary complete conflict receipt is retained at
`data/layline_insider_v430/primary_full_receipt.json`, SHA-256
`be3b07d9f6cb08c47a3b23a0d789e0efb0ff2a48a3e9af74b1c00d3f2b976502`;
its lightweight tracked summary is `LAYLINE_2005_ISSUER_RECEIPT.json`.

The independent review found that the 19,474 retained primary conflict
groups each differed only in `url` among the fields preserved in that
receipt. The author reports that a single insider filing can be listed under
multiple reporting-owner and issuer entrances. The primary implementation did
not retain `filerCik` or the full header CIK values, so this sensitivity must
rescan the fixed compressed ZIP itself and explicitly check them. It is not
permitted to assume two URLs are equivalent merely because their tickers are
the same.

Use the same fixed source ZIP, same 713 candidate-label/month pairs, exact
ticker rules and `[signal - 12 calendar months, signal)` window as the
primary protocol. The primary temporal and issuer exclusions are unchanged:
any nonempty date-of-filing-date-change, invalid/missing acceptance date,
filing/acceptance date disagreement, invalid XML issuer CIK, or differing
populated header CIK makes the affected row uncertain. All primary source
checksums and sizes must be reverified before and after scanning.

Group candidate-source rows by accession. A group may be accepted only when
all its rows have the same normalized filed ticker, filing date, 14-digit
acceptance timestamp, raw date-change field, normalized XML issuer CIK,
normalized header issuer CIK (including whether missing), and issuer name;
all other fields above must satisfy the primary rules. The only allowed
variation is the archive URL and `filerCik`. For **every** row, the URL must
be HTTPS on `www.sec.gov` or `sec.gov`, with path
`/Archives/edgar/data/<numeric-cik>/<18-digit-accession>`; its final path
component must equal the accession number with hyphens removed, and its
numeric CIK component must equal that row's valid `filerCik` after removing
leading zeros. Missing, malformed or mismatched URL/filer data, or any
material-field discrepancy within an accession group, excludes the **whole**
group and records all versions and reasons. Do not choose a favorable row.
Identical rows are deduplicated; retain all distinct URLs and filer CIKs for
each accepted issuer observation. A filtering limitation remains: only
candidate-ticker rows are scanned, so this cannot rule out an accession
appearing under a non-candidate ticker elsewhere in the source.

For each pair, list all accepted distinct issuer CIKs as `NONE`,
`ONE_ISSUER_OBSERVED`, or `MULTIPLE_ISSUERS_OBSERVED`; preserve uncertain group
counts and reasons, all candidate pairs and all conflicting groups in an
ignored detailed receipt, and bind it by SHA-256 in a compact receipt. A
`NONE` or zero observations is not proof an issuer did not exist. Report
unmatched/multiple categories and monthly denominators. A unique issuer does
not prove the identity or price source of a security, prevent symbol reuse,
establish historical source availability, determine fillability or entitle
any price splice. All strategy/account gates remain UNKNOWN.
