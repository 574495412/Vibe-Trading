# Qwest 2004: limited issuer, ticker and identifier triangulation

**POST_HOC_LEADS_ONLY; NOT_ADMITTED.** This case was selected after the
existing 2005 candidate and FTD classifications were known. It does not
establish the identity of a vendor price series, the historical publication
time of FTD data, continuous listing, an executable price or factor returns.

## Public source evidence

* Qwest Communications International Inc.'s [2004 third-quarter release](https://media.corporate-ir.net/media_files/nys/Q/reports/Q304.pdf)
  is dated November 4, 2004 and names the company with the symbol `NYSE: Q`.
  The local copy is `data/qwest_2004_primary/qwest_2004q3.pdf` (135,719 bytes;
  SHA-256 `4bab6dce2368cf04971e098cab417fd96558c172fcc73d51d1537094720cdfd2`).
  Its document date precedes the 2005 signal dates below; that date and the
  current copy do not authenticate the original website's first publication
  or every historical revision.
* PNC's investor-relations [13F filing page](https://investor.pnc.com/sec-filings/all-sec-filings/content/0001193125-04-133515/d13fhr.txt)
  identifies the filer as The PNC Financial Services Group, Inc., labels the
  filing as published August 6, 2004, and contains a signed date of August 6,
  2004 with quarter ended June 30, 2004. Its holdings table reports `QWEST
  COMMUNICATIONS INTL IN`, class `COM`, and a nine-character CUSIP. The HTML
  copy is `data/qwest_2004_primary/pnc_2004_13f.html` (1,002,378 bytes;
  SHA-256 `84e6717e6e541cbd863660d77bcbcd0b3f954add763336ddb875742d0c324942`).
  PNC is the fund filer, not the issuer. Its displayed filing date does not
  prove the SEC acceptance timestamp or that today's page is an original 2004
  web snapshot. The truncated 13F name is associated with the issuer name in
  the Qwest release as an inference, not an authenticated security master.
* A later [issuer organizational-action form](https://s21.q4cdn.com/756714007/files/doc_downloads/1/01_CTL-IRS-Form_8937_Qwest_Tax-Treatment-Change.pdf)
  identifies Qwest common stock, its symbol and the same identifier. It is a
  **2012** source, so it supplies retrospective context only and cannot prove
  that information was available to a 2005 strategy.

## Local FTD comparison

The existing fixed 713 label/date diagnostic contains seven `Q` candidate
observations classified as a unique nine-character FTD text. All seven FTD
strings equal the literal reported for Qwest common stock in the 2004 PNC
filing. The signal dates are January 31, March 31, April 29, May 31, August
31, October 31 and December 30 of 2005; the last FTD settlement observation
is January 3, 2006. This is seven label/date observations, **not seven
securities**. The publisher's source label is `Q-201103`, which contains
retrospective information; stripping it to `Q` was part of the earlier
diagnostic and cannot itself establish historical identity.

The three pieces—the issuer's dated ticker statement, a manager's reported
common-stock identifier and matching FTD text—are mutually consistent
**for this selected case**. They do not independently certify the FTD issuer
or CUSIP, uninterrupted validity, a historical price vendor's row, or when
the presently downloaded FTD vintage was made public. The 13F and FTD sources
may also share underlying market information; their agreement is not treated
as independent statistical evidence. No dates, names or values have been
inserted into the research account. No candidate or economic gate changed.

## Reproduce

The two public documents were downloaded directly from the PNC and issuer
hosting sites, not from the SEC archive. Their actual bytes remain under the
Git-ignored data directory; the source-to-historical-vintage relationship and
any reuse rights still require separate review. From the repository root:

```sh
shasum -a 256 agent/research/high_quality_factors/data/qwest_2004_primary/pnc_2004_13f.html agent/research/high_quality_factors/data/qwest_2004_primary/qwest_2004q3.pdf
rg -n -i -C 1 'QWEST COMMUNICATIONS|749121109|Published on August 6, 2004' agent/research/high_quality_factors/data/qwest_2004_primary/pnc_2004_13f.html
swift -e 'import Foundation; import PDFKit; let d = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1]))!; print(d.page(at: 0)?.string ?? "")' agent/research/high_quality_factors/data/qwest_2004_primary/qwest_2004q3.pdf | rg -i 'November 4, 2004|NYSE: Q'
PYTHONPATH=agent python - <<'PY'
import json
from research.high_quality_factors import sec_ftd_2005_identity_audit as p
from research.high_quality_factors import harvard_13f_ftd_2005 as h

archives = [p.DATA / name for name in p.ARCHIVES]
for name, expected in p.ARCHIVES.items():
    assert p.digest(p.DATA / name) == expected
assert p.digest(p.TARGETS) == p.TARGET_SHA
assert p.digest(h.PRIOR_DETAIL) == h.DETAIL_SHA
old = json.loads(h.PRIOR_DETAIL.read_text())
selected = [r for r in old if r['category'] == 'one_nine_character_cusip']
observed = h.recover_ftd_observations(json.loads(p.TARGETS.read_text()), archives)
q = [(r, o) for r, o in zip(selected, observed) if r['candidate'] == 'Q']
assert len(q) == 7
assert all(r['signal_date'] == o[0] and o[1] == '749121109' for r, o in q)
for name, expected in p.ARCHIVES.items():
    assert p.digest(p.DATA / name) == expected
print('Q label-date observations agreeing with the PNC identifier:', len(q))
print('signal dates:', ', '.join(r['signal_date'] for r, _ in q))
PY
```

This deliberately reports no source price or factor performance. Availability,
security identity, all-US coverage, event completeness and real fills remain
unverified.
