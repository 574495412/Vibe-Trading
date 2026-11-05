# Nasdaq historical list: retained spot-check and full-comparison blocker

Status 2026-11-03: **full comparison not performed**. The SEC browser index
exposed a searchable rendition of [Exhibit N-1, as of August 9, 2005](https://www.sec.gov/files/rules/other/nasdaqllcf1a4_5/n_secur2005.pdf),
but two local download attempts (the SEC `/files/rules/...` and `/rules/...`
paths) returned HTTP 403. No PDF bytes, byte hash, locally rendered pages,
complete row extraction, or full-cohort counts are available. The protocol
in `NASDAQ_20050809_PROTOCOL.md` remains blocked at the first input gate.
Search-index text and an attempted browser screenshot are not substitutes for
the required archived PDF and visual validation of every matched row.

Two explicitly selected **illustrative, unverified extraction** rows from the
web rendering deserve follow-up. The index associates page 57 with NVLS,
Novellus Systems, Inc., and page 54 with NVSL, Naugatuck Valley Financial
Corporation; both rows have registration type `12(g)` and issue type `Common
Stock or Equivalent`. Their juxtaposition is a post-hoc diagnostic of a
possible ticker/issuer collision, not proof that either underlying dataset
or its price history is correct. The screenshot was not obtained in a form
that could be retained and independently reviewed. Treat both page/row
references as provisional pending PDF access and rendering.

The same 713-pair detail contains multiple observed issuer CIKs for the
source label `NVLS-201206` across the year; five August–December rows appear
in the retrospective 548-row intersection. This statement uses the whole
year's observations and must not become a historical filter. The PDF has no
verified link to the vendor security or price bar, and the list's publication
date relative to the August signal remains unknown. Thus the spot-check does
not establish the correct source, effective identity at August 31, or any
continuous security identity. The published list's stated August 9 date is
its coverage date, not evidence of publication or availability.
