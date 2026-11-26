# Local Anticor allocation arithmetic

`anticorrelation_allocation(relatives, *, window=30)` returns a labelled raw
weight Series and JSON-safe diagnostics. It never computes wealth or account
NAV. Columns are a fixed set for this call; rows retain their ordered naive
daily calendar. The caller owns original units, events, source start and cutoff.

Reference: [Marigold Anticor at
00af0d4ce30c184a212203c3dcb2cb76a820f925](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/anticor.py),
with [tools.py population
moments](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/tools.py)
and the [complete FMIT
license](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/LICENSE).
Source SHA256 is `16de088fb5cab2819f555c32108bf98d61e499521ad000a60302964c7f091747`.
Source files are read-only references; no source package import, execution,
vendoring, wealth evaluator or feedback message is used.

The fixed Python branch uses arithmetic price relatives, current-window column
i against preceding-window column j, and population moments computed with
pandas rolling means. Current mean i must exceed current mean j and M[i,j]
must be positive. Each eligible claim includes M[i,j] and only the individually
negative diagonal bonuses. A NaN diagonal adds no bonus and does not remove an
otherwise valid claim. Each donor sends its entire prior recursive weight in
proportion to its outgoing claims; a donor without claims retains its weight
and can receive incoming transfers. Updates are simultaneous `b+in-out`.
There is no market-price drift, optimizer, cash sleeve, renormalization or clip.

Uniform weights begin a fresh replay for every invocation. Every observed row,
including the final as-of row, updates next-session weights. Source `B[-1]`
instead describes the weight entering its final input row and omits that final
update. The local callback explicitly requests the post-observation next-day
target. Fewer than two windows is warmup uniform; a mature incomplete final
matrix is UNKNOWN. The input adapter separately requires enough actual closes.

The frozen conservative local rule skips a whole old two-window matrix if any
asset has an unknown/nonpositive/nonfinite ratio; it retains the prior weights
on that original date. It never compresses dates, fills ratios with one or
resets weights after an old gap. The final two-window matrix must be fully
known. These guards differ from source pairwise NaN handling.

Population-moment cancellation is retained. A nonfinite or nonpositive variance
on either side makes that correlation undefined and contributes no claim;
in particular, two negative variances cannot create a usable positive product.
This is an explicit local numerical guard, not bitwise source equivalence.
An infinite correlation raises UNKNOWN, taking precedence over the generic
nonfinite-no-claim wording. Correlations are not clipped to [-1,1].

Every raw update must be finite, have minimum at least -1e-12 and mass error at
most 1e-10. A negative final raw weight raises UNKNOWN even inside that numerical
tolerance. No tiny-weight repair or normalization is allowed. Diagnostics retain
raw final matrices, means, claims, transfers and weights before the final update.

The monthly Top10/drop1 wrapper, fixed source start, original budget and actual
next-open cash execution are owned by the study protocol and native account.
This Git ratio/direction/no-drift branch differs from the linked paper's log,
opposite correlation orientation and closing-weight drift. No paper returns,
daily fixed-universe account reproduction or profitability is claimed.
