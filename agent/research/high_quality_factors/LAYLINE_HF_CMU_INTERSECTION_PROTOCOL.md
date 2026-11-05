# Post-hoc issuer-observation and candidate-price intersection

Frozen 2026-11-03 after the separately calculated issuer and HF/CMU
descriptive results were already known. This is a post-hoc data-quality
intersection, not a preregistered factor, a security-identity crosswalk, an
investment selection, account replay or economic test. No source value is
fed to the frozen candidate or account.

After the first intersection was calculated, the labels for the two
one-issuer classes were renamed for clarity; no membership, source, outcome
or count changed. The initial protocol, code snapshot and receipt remain in
`LAYLINE_HF_CMU_INTERSECTION_INITIAL_PROTOCOL.md`,
`layline_hf_cmu_intersection_initial.txt` and
`LAYLINE_HF_CMU_INTERSECTION_INITIAL_RECEIPT.json`. In particular, zero
excluded rows under a relaxed rule is **not** a claim of zero uncertainty.

Use exactly the previously fixed 713 2005 candidate-label/signal pairs. Read
the post-hoc same-day filing-change issuer sensitivity summary
`LAYLINE_2005_SAME_DAY_CHANGE_RECEIPT.json`, SHA-256
`b72b32c183a507ca3d53ff662d914a58121117d6cab30820b6da725ad2b86c3c`; the
HF/CMU price-comparison summary `HF_CMU_CANDIDATE_RECEIPT.json`, SHA-256
`138dfc1ea09f10e9ee4812d082472dc4997b825984afd0528a347b689b9f1156`; and
its locally retained detailed file `data/hf_cmu_candidate/pairs.json`,
SHA-256 `0f0bce846d18765c553dc4341004cd1c604ea18ffc69623ba7c34cb41303414b`.
Verify all three bytes before and after use, and require the HF/CMU summary's
embedded detail hash to match. Price detail contains source-derived prices;
keep it and any per-pair derived output under ignored `data/`.

Join the issuer and price classifications on the signal date, original
source label, and candidate ticker, requiring unique keys and an exact 713/713
one-to-one match. Never infer a join from ticker alone. Preserve all issuer
categories and price-comparison categories. Split `ONE_ISSUER_OBSERVED` into
`one_no_excluded_rows_under_relaxed_rule` versus
`one_with_excluded_rows_under_relaxed_rule` using
the existing count of excluded issuer records; retain `NONE` and
`MULTIPLE_ISSUERS_OBSERVED` as separate rows. The price categories are
`agree`, `disagree`, `cmu_file_missing`, `cmu_date_missing`, plus any other
explicit source categories; do not silently drop any category. Check that
the 4 × all-categories count reconciles to 713 and each original marginal
total. Report the full table, categories per month, and all unmatched/conflict
details and source hashes in a deterministic local receipt; do not select
better-performing subgroups or inspect outcomes/returns.

This is especially limited: the 713 candidates were already selected using
later observed minute bars; issuer CIK is not a permanent security ID, and
same-day filing/change dates do not prove no later corrections. Agreement of
two source opens does not prove their identity, independent upstream source,
price adjustment, historical availability, order fill or data-use rights.
An intersection is not a calibrated probability of correctness and does not
permit admission of any candidate price. Keep prior primary and sensitivities
unchanged and retain the original account/factor gate UNKNOWN.
