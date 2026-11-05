# SEC-derived identity leads: exact-label comparison

Status: **UNVERIFIED_LEADS_ONLY**. This data-source investigation does not
establish point-in-time membership, a permanent security master, a price join,
or a tradable account. No factor, forward-return or account result was run.

## Frozen sources

The independent *project* candidate is
[royelee/delist-detection at commit 806078a02b02f9b4d01ddcd7eb7e8fc4eb8db5de](https://github.com/royelee/delist-detection/tree/806078a02b02f9b4d01ddcd7eb7e8fc4eb8db5de).
Its published output draws on SEC filings and other sources, including
OpenFIGI; some input observations and source infrastructure may overlap with
other sources, so agreement does not prove statistical independence. The
repository code has an MIT license; rights to reuse the underlying third-party
data, especially OpenFIGI-derived content, have **not** been established.
Downloaded outputs and the complete per-label file are held locally in the
Git-ignored `data/royelee_delist_806078/` directory and are not redistributed.

The published `run_manifest.json` reports an `as_of` of 2026-09-25 and a
producer `code_version` of `7c7e370-dirty`. That is not proof that the pinned
repository commit above generated these outputs. The producer reports 609
uncertain rows, 154 disputed rows, 39 fix and 496 check review entries, and
cached model-assisted merger-term answers. Its labels, suggested FIGIs,
values and `confirmed` verdicts are source claims to audit, not proof. The
history is reconstructed retrospectively and does not supply validated
historical publication/availability timestamps.

The counterpart is the existing Johnbrick release's
`membership_intervals.parquet`, SHA-256
`1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.
The comparison script verifies source files against pinned hashes before and
after reading. Its other input hashes are printed in the output receipt.

## Exact-label, dated overlaps

We match a source seed's exact ticker and its reported `as_of` date to a
Johnbrick membership interval using `[start,end)`, only from 2004 through
2025. Each seed is a sparse observation; it is not propagated across an
interval. We do not normalize tickers, strip suffixes, merge price histories,
infer identities from CIK, or turn the publisher's verdict into admission.

| Measure | Count |
| --- | ---: |
| Johnbrick source labels | 1,742 |
| Labels with at least one exact, date-overlapping seed | 676 |
| Labels with no such seed | 1,066 |
| Labels linked to multiple source IDs at different times | 25 |
| Labels with multiple IDs on an identical date | 1 |
| Labels touching a source `uncertain` security/seed/ending | 13 |
| Labels touching an ID in source `disputes` | 8 |

The 14,674 overlapping seed rows comprise 14,655 publisher-labelled
`confirmed` and 19 `uncertain`; these are the publisher's classifications,
not independent confirmation. A label with no overlap is not proven wrong;
one linked to multiple IDs over time is not automatically an error either.
Publisher uncertainty, disputed IDs and same-day conflicts are retained per
label, even where another observation is marked confirmed. The 1,742-label
detail is in the ignored `overlap_candidates.json`, SHA-256
`2da5ab206bbcf11fe68ac9dae3a5fd0571db248ab330fd77d992edba3d5b1679`.

## A source-backed conflict: CB and ACE

The candidate source associates `CB` on 2012-06-29 with two different source
security IDs, one named ACE and one named the old Chubb Corporation; both
seed observations are marked uncertain. The ambiguity recurs on several
dates in 2012–2014. In the already downloaded Johnbrick package, `CB` and
`CB-201601` have overlapping membership intervals during that period; their
2012 price-source labels are respectively Yahoo and WIKI. This does not prove
which company either historical price row actually describes.

The acquirer's [SEC 8-K](https://www.sec.gov/Archives/edgar/data/896159/000119312516430900/d113231d8k.htm)
states that ACE's shares began trading as `CB` on 2016-01-15 and the old Chubb
Corporation's `CB` shares ceased trading after the merger. Old shares became
cash **and** shares of the acquirer. The filing demonstrates why the same
ticker cannot be treated as a permanent security ID and why this case cannot
be represented as an assumed cash-only delisting. It does not independently
establish the identity or price basis of the two downloaded series, the
payment timing, or the other 1,741 labels.

## Reproduce

With pandas and a parquet reader installed, and the frozen local inputs in
place:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/audit_sec_identity_leads.py \
  --output /tmp/sec_identity_leads.json
```

The script checks five input SHA-256 digests, preserves all matching and
unmatched labels, rejects overlapping Johnbrick intervals and checks the
inputs again before writing. A checksum proves byte correspondence only.
Use the retained discrepancy as a queue for primary-source review, never as
an automatic security-master or factor-input admission.
