# Local exact-month medium-run reversal inputs

`medium_run_reversal_inputs` binds six exact calendar-month returns at lags
13–18 to the existing decision grid. `momrev_monthly_inputs` remains the owner
of complete XNYS-month close admission, missing-price propagation, event
boundaries and eligibility. Its existing prior-37-month identity guard is
retained exactly; the six-month formation window is not a shorter history or
holding contract. Missing months are not squeezed and missing returns are
never observed zeros. No existing source or account behavior changes.

Pinned OpenSourceAP MRreversal, commit9f053398c4995651d822e90d81526d0644c6f3e5,
compounds calendar lags13..18 and metadata sets a negative direction. Python
fills observed missing returns with zero but excludes all-missing windows;
legacy Stata retains an all-zero product on observed missing rows. This local
adaptation requires all six actual returns. Absent months, unknown prices and
known nonordinary boundaries stay UNKNOWN. It is not CRSP total-return or
paper replication, a test of all missing-value source branches, or a separate
independent economic mechanism. Source metadata is2_likely/3_distant, describes
June/12-month portfolios, and differs from local monthly price-only labels and
unchanged Top10/drop1 funding. Registry/FA gates precede funded combinations.

The longer LRreversal formation window, lags13..36, is already the continuous
old-return input in native MomRev. Verify the numerical equivalence and retain
it as a duplicate component; do not count another definition, FA or account
merely because its source name or sign differs.
