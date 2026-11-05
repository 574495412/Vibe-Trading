# Post-hoc suffix-removal leads: fixed data-only protocol

Written on 2026-11-03 **after** observing that all 426 previously fixed
exact-label DoltHub gap lookups returned no row and that 422 labels carried
a `-YYYYMM` suffix. This is an explicitly post-hoc data-coverage follow-up,
not a prespecified performance test, securities crosswalk or account input.
Keep the original exact-match receipt unchanged.

Using the already recorded original 426 gaps, consider only labels matching
the fixed ASCII regex `^(.+)-([0-9]{6})$`; remove that final suffix and query
the fixed DoltHub revision `7r5hhqcc65mufo48tlpr29bbts05pu3m` for that bare
ticker at the same next-session date. Do not infer identity from the suffix,
its date, a later price, or the presence of a match. Record a mapping as a
potential collision whenever two active original source labels at the signal
date normalize to the same bare ticker. Separate unavailable query from a
successful empty result, invalid/nonpositive opens and positive opens.
No price, label, membership, or action is automatically rewritten; no factor,
IC, return or account metric is computed. Record all 422 pair outcomes,
SQL and response hashes, original source and code hashes, fixed revision,
year/date denominators and incomplete query counts. If the original gap set
or its receipt changes, or matches/duplicates are ambiguous, fail closed.

Removing a source suffix can conflate recycled or contemporaneously distinct
securities. DoltHub's `FB` symbol table currently identifies a different ETF
while its 2022 historical FB bar refers to a different economic security;
that pre-observed case illustrates the risk and is not proof about any
particular candidate below. The query is posterior to the exact-label audit,
and must not be used to select securities or infer executable fills. Separate
independent evidence of historical security identity, source price basis,
vintage, data rights and an actual account fill is still required.
