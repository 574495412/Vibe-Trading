# Retrospective, single-date Nasdaq-name comparison protocol

Written 2026-11-03 **after** the 713/548 results, the 56-row August count,
the NVLS cross-month issuer conflict and the two illustrative SEC rows were
observed, but **before** any full-cohort comparison. This is a post-hoc data
quality investigation, not a historical selection rule or security crosswalk.

Restrict the prospective comparison to all 56 `(source_label, candidate)`
observations at signal date 2005-08-31 from the existing 713-row detail
(SHA-256 `3872de49c287c4a58158095bb658d555235c1ab99f785e501a868dea27987fbc`).
Compare the exact candidate string, without fuzzy name matching or repair,
against every row of the SEC-hosted Nasdaq Exhibit N-1 describing 2005-08-09.
Preserve unmatched candidates, repeated symbol rows, issuer name, registration
type, issue type, PDF page and exact source row. No hit does not imply an
invalid security: this is one exchange-specific list, at an earlier date.
No result may be extrapolated to August 31, any other signal, or all issuers.

First obtain the complete source PDF and record its URL, download timestamp,
SHA-256, file size and page count. Parse with layout-preserving extraction;
independently inspect rendered PDF pages containing **every** reported match
and preserve row/page-level evidence. Missing source, parse ambiguity,
incomplete pagination, unverified matches and extraction failure must remain
explicitly unknown, not silently become negative matches. Report separate
machine-parsed and visually verified counts if they differ. Archive the exact
input population and script hash for reproducibility.

The source describes the security list as of August 9; source publication
before August 31 has not been established. The vendor's historical price bars
have no verified permanent-security identifier linking them to this list.
Therefore even a verified matching row is retrospective evidence about a name
and issue type on August 9 only, not a signal-time security ID, price binding,
unique share-class continuity or basis for retrospective admission.
