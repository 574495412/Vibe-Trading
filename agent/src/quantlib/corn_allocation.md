# Native single-expert CORN allocation

`correlation_driven_allocation(relatives, reference_weights=None, *, window=5,
rho=.1)` implements the fixed mathematical rule independently. It is a local
native quantlib extension, not an upstream official strategy, source account
engine, or evidence of account returns. The native SignalEngine and cash
backtest own holdings, fills, costs, settlement, and financial outcomes.

The reference is Marigold/universal-portfolios commit
`00af0d4ce30c184a212203c3dcb2cb76a820f925`, `universal/algos/corn.py` and its
`tools.opt_weights` default return objective. Archived source is read-only
formula reference under FMIT; this module does not import, execute or copy the
source package, does not run its wealth simulator, and sends no feedback.
The source study freezes the default expert window5/rho.1; the docstring's
recommended rho0 is not substituted. This is not CORN-U/K or a claimed
replication of the paper's financial performance or pre2023 source bytes.

The caller supplies an admitted, ordered, unique, naive actual-session daily
ratio DataFrame through one completed decision close. It must retain missing
rows and the real session calendar. The current five-row query must be wholly
known, finite and positive. Historical candidate i uses the five rows ending
before i and its observed target row i. Only complete positive windows and
targets participate; old unknown windows are counted, not compressed out of
time. A zero-variance Pearson correlation is unmatched. Finite raw correlation
is compared directly with rho, without threshold tolerance or sign changes.
The caller remains responsible for price units, event admission, actual XNYS
grid and cutoff; this pure function does not infer missing sessions.

The matched targets C define
`maximize mean(log(max(1 + (C-1) @ w, .0001)))`, `w>=0`, `sum(w)<=1`.
Implicit cash has relative1. Returned weights are not normalized to full
investment: cash may be optimal. All matched target values must be at least
the source floor .0001 so the log objective is concave throughout the feasible
domain. A smaller matched value raises UNKNOWN rather than being discarded.

One deterministic SLSQP solve uses a uniform initial vector, analytic
gradient, maxiter2000 and ftol1e-12. Feasibility tolerance is1e-10 and absolute
KKT tolerance1e-7. Only values within1e-12 of bounds are clipped. The certificate
checks active stationarity, inactive dual inequality, budget complementarity
and feasibility. Unsuccessful solving, nonfinite arithmetic, invalid current
query or failed certificate raises UNKNOWN. Source random input perturbation
and unsuccessful-zero fallback are not implemented; there are no retries,
regularization, source-branch switches or post-result weight normalization.

With no matched history, source uniform initialization is returned. This is
distinct from invalid current history or failed solving, which cannot use that
fallback. At most window ratio rows return supplied valid actual reference
weights, with implicit cash permitted; absent reference uses uniform source
initialization. Full research decisions have mature history, so this short
branch cannot substitute for missing current observations in those decisions.

Diagnostics are JSON-safe and retain original target indices and dates,
correlations, excluded historical windows, matched support, solver certificate
and cash mass. Historical matched log growth is a mathematical fit diagnostic,
not a forward label, factor validity, independent OOS result or account CAGR.
Source fixed-pool daily trading versus local Top10/monthly/next-open mapping
must remain explicit in the owning study. No standalone Registry/FA claim
follows an allocation function.
