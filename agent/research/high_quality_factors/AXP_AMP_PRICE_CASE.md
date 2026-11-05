# AXP/AMP price and distribution basis: retrospective case

**Status: NOT_ADMITTED.** This is a targeted case selected after inspecting
the evidence, not a preregistered test, factor result, account replay, or
evidence of actual fills. It clarifies why a source's price-adjustment field
cannot be used as an account share ratio.

## Source facts and timing

The [American Express announcement filed with the SEC](https://www.sec.gov/Archives/edgar/data/4962/000090342305000632/amexco8k-ex99_0824.htm)
dated 2005-08-24 described a 2005-09-19 record date, 2005-09-30
distribution and one AMP share per five AXP shares, with cash instead of
fractional AMP shares. The contemporaneous [preliminary information statement](https://www.sec.gov/Archives/edgar/data/820027/000104746905021761/a2158640zex-99_1.htm)
distinguishes AXP regular-way and ex-distribution markets and AMP
when-issued trading; a sale in the regular-way market between record and
distribution dates can transfer the entitlement. Those terms alone do not
identify a particular account's trades or credited assets.

An [issuer document dated 2006-03-03](https://media.corporate-ir.net/media_files/irol/64/64467/canadianshareholders.pdf),
pages 2–3 footnotes, presents a Canadian-tax valuation illustration using
NYSE-only 2005-09-30 closing values: AXP before distribution $57.44, AXP
ex-distribution $50.28 and AMP when-issued $35.80. These are issuer-stated
historical valuation values, not independently authenticated fills. The PDF
was retrieved 2026-11-03 and is retained only in ignored `data/`; its 55,535
bytes hash to `9b42255324bc8fc0c2063cb609c6502e77c5ace5e2a826837fd59fa1ab126065`.
Because it was issued in 2006, it must not be represented as a 2005
information timestamp. The document's Canadian-tax method is not adopted as
the research account's tax or valuation policy.

## Case arithmetic

The numbers below are source values, not account performance. The fixed
S&P price file is hash-checked before and after reading. Its exact labels
and rows are not independent verification of a permanent-security mapping.

| Source / value | USD or ratio |
| --- | ---: |
| Issuer: pre-distribution AXP close | $57.44 |
| Issuer: ex-distribution AXP close | $50.28 |
| Issuer: AMP when-issued close | $35.80 |
| Announced AMP shares per AXP share | 0.2 |
| Vendor: AXP 2005-09-30 `close`, source `yahoo` | $50.2772331238 |
| Vendor: AMP 2005-09-30 `close`, source `yahoo` | $35.7999992371 |
| Vendor: AXP 2005-10-03 `stock_splits` field | 1.1424654404 |

The issuer values satisfy $50.28 + 0.2 × $35.80 = $57.44 per AXP share.
The corresponding vendor-label sum is approximately $57.437233. Multiplying
the vendor AXP close by the later field produces approximately $57.440001.
These agreements are consistent with a retrospective *price-basis* adjustment;
they do not independently establish the vendor's method or historical vintage.
In particular, **1.142465 is not the 0.2 child-share entitlement**.

For illustration only, marking a parent at the issuer's $57.44 cum-rights
value and additionally marking an AMP claim at 0.2 × $35.80 would count the
same $7.16 twice: the hypothetical combined mark would be $64.60, about
12.47% above $57.44. That is an arithmetic error example, not a realized
account loss or gain. A valid actual ledger requires an evidenced consistent
valuation basis, entitlement transfers, fractional-cash proceeds and their
availability, security identities and actual stock credit/sellability. The
current simplified no-due-bill model does **not** establish those facts for
this event; the account and factor gates remain UNKNOWN.

## Reproduce

With pandas and PyArrow, the fixed input price snapshot, and the retained
hash-matching issuer PDF:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/axp_amp_public_price_case.py /tmp/axp-amp-price-case.json
cmp /tmp/axp-amp-price-case.json agent/research/high_quality_factors/AXP_AMP_PRICE_CASE_RECEIPT.json
```

The [receipt](AXP_AMP_PRICE_CASE_RECEIPT.json) records source and code hashes,
the exact vendor rows and the calculation. The three issuer price values are
manually transcribed from the cited PDF, **not automatically extracted** by
the script; consult the linked pages to verify that transcription. Hashes
bind bytes but do not prove source accuracy, historical availability or data
rights.
