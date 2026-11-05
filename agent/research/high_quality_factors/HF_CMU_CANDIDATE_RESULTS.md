# 2005 candidate minute opens: comparison with the CMU archive

**Status: NOT_ADMITTED; not an account or factor result.** Of the 713
post-hoc text candidates from the prior [label diagnosis](HF_2005_LABEL_DIAGNOSTIC_RESULTS.md),
603 have positive values under the same candidate text and date in the
2007 CMU daily archive. With a tolerance fixed before this price comparison
of 1% relative or $0.01 absolute, 595 agree and 8 disagree. A further 77
have no matching CMU ticker file and 33 have a file but no matching date.
All 713 have exactly one positive-price, positive-volume 09:30 minute row in
the fixed snapshot; a bar is not proof of an executable opening fill.

The **713 were selected after inspecting the earlier coverage and applying a
stricter collision rule**. This follow-on numerical comparison was frozen in
[HF_CMU_CANDIDATE_PROTOCOL.md](HF_CMU_CANDIDATE_PROTOCOL.md) before the price
comparisons; the selection itself was not an unseen or random sample. The
595/603 overlap is a descriptive agreement count within that selected set,
not an estimate of market-wide data accuracy or a reason to splice prices.
The 110 unavailable CMU observations remain unknown, not failed or zero.

All 12 month-by-month denominators and status counts, the pinned source
hashes and detail-file hash are in [HF_CMU_CANDIDATE_RECEIPT.json](HF_CMU_CANDIDATE_RECEIPT.json).
The eight disagreement pairs are retained in the local ignored detailed
evidence. For example, on 2005-08-01 the candidate label `CEG` has an HF
open of $0.01 and a CMU open of $59.50; no cause or correct source has been
established. Other disagreements include `GLK` on 2005-02-01 and 2005-03-01.
The local detailed file contains vendor-derived prices and is not included
in Git; applicable data rights require verification before redistribution.

The two sources could share upstream information, and CMU's 2007 sample may
omit earlier delistings. Matching ticker text, a price close to another source
or a 09:30 timestamp does not establish permanent-security identity, share
class, adjustment basis, source-vintage availability, exchange halt status,
order liquidity or a fill. No record is joined into the original S&P data or
fed to the research runner; its frozen diagnostic and account remain UNKNOWN.

From the repository root, with the retained fixed files and research
dependencies:

```sh
mkdir -p agent/research/high_quality_factors/data/hf_cmu_candidate
PYTHONPATH=agent python agent/research/high_quality_factors/hf_cmu_candidate_audit.py \
  /tmp/hf-cmu-summary.json agent/research/high_quality_factors/data/hf_cmu_candidate/pairs.json
cmp /tmp/hf-cmu-summary.json agent/research/high_quality_factors/HF_CMU_CANDIDATE_RECEIPT.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_hf_cmu_candidate_audit.py -q --import-mode=importlib
```

The command verifies the input receipt, manifest, archive, parser and all 12
shards before and after reading. The summary binds the detailed output by
SHA-256; byte identity is not independent source authentication.
