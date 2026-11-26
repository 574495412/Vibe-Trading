# Local Anticor input contract

`anticorrelation_relative_history(price, events, symbols, as_of, *, window=30)`
returns all adjacent-close ratios through the exact completed decision session.
Use `load_hrp_history` to SHA-check and load the existing immutable CSV pair;
this adapter collects no data and computes no targets or account returns.

Price and boolean event matrices must have exactly matching unique columns and
the same complete ordered naive XNYS session axis. Selected asset names must
be distinct and present; returned columns are sorted. The as-of is an actual
midnight date on that axis. A monthly schedule belongs to the native caller.

Ratios use adjacent actual rows only. The first ratio remains NaN. A missing,
nonpositive, nonfinite or unrepresentable numerator/denominator invalidates that
ratio; a bad close therefore invalidates both adjacent ratios. A known event
invalidates only its own session ratio. No interpolation, forward fill, initial
one or calendar compression is used. Historical gaps remain on their dates.

At least 2*window+1 actual closes are required, so the last 2*window ratios need
no synthetic initial observation. All assets in that final matrix must be
finite positive or the result is UNKNOWN. This is a stricter local admission
guard than the pinned Git source's pairwise missing-correlation behavior.

The native quantlib owner independently implements the pinned Python30 rule;
see `src/quantlib/anticor_allocation.md` for source, license and differences.
Pure-split causal price units, cash-dividend exclusions and known nonordinary
flags remain conditional existing inputs, not historical-vintage certification.
