# Native mature-SMA OLMAR allocation

`online_allocation.moving_average_reversion` and `simplex_weights` independently
implement the published OLMAR mature-SMA update. Source reference is
Marigold/universal-portfolios `00af0d4ce30c184a212203c3dcb2cb76a820f925`,
declared0.4.17. Its code is FMIT (Feedback MIT),not plain MIT;captured files
are read-only references,not imported or copied into this native implementation.
No external portfolio/account engine is used and no feedback message is sent.

For source defaults window5,epsilon10,SMA,predict xhat=mean(last5prices)/last.
Let d=xhat-mean(xhat),lambda=max(0,(epsilon-b'xhat)/(d'd)) if d'd!=0,else0.
Project b+lambda*d onto the nonnegative unit simplex. The projection is the
Euclidean solution;native centers by the vector maximum for numeric stability.
It does not promise that projected weights attain epsilon or that historical
forecast values are account returns. Constant predictions leave b unchanged.

The native integration uses original monthly fundedTop10/drop1 and adaptive
budget rather than the fixed-universe/free-daily-close upstream experiment.
The upstream Algo `_step_through` supports actual `held_b` at its last step.
The local adapter normalizes selected actual holdings'known opening notionals;
new stocks have zero reference mass,and absence of selected holdings uses the
source uniform initialization. The execution-open state affects sizing only;
the SMA price signal uses completed decision-close data. This funded/sampling/
membership mapping is a local adaptation,not full source strategy replication.

`online_allocation_inputs` reuses native hash/grid history admission. It requires
at least6pastcloses for the mature branch,all5SMA prices finite and positive,
and no known nonordinary event inside that window. No source missing-fill,
EMA,warmup raw-price prediction,leverage or new regularizer is added. Existing
pure-split/price-only risk indices exclude cash dividends and are not full
total-wealth histories. Actual cost/settlement/whole-share constraints and
accountprofit remain owned by native SignalEngine/backtest/actualSQLitebench.
# Local mature PAMR variant0 extension

`passive_aggressive_reversion` additionally implements the fixed
universal-portfolios00af0d4ce30c184a212203c3dcb2cb76a820f925 PAMR default
variant0: epsilon0.5, source step cap100000, nonnegative unit-simplex
projection. C500 is unused in this variant; variants1/2 are unsupported.
Completed two-close price relatives come from `price_relative_window`;
the existing actual-opening-holdings `funded_reference_weights` adapter is
unchanged. Missing values, price/unit boundaries and unsupported source inputs
remain unknown, rather than source REPLACE_MISSING imputation.

Constant relative vectors keep the reference weights. The native formula
explicitly handles source inf/nan step division at zero dispersion before the
cap, avoiding warnings while retaining the resulting weights. Projection does
not guarantee epsilon feasibility and the observed relative is not a forecast.
This is an independent mathematical implementation after read-only FMIT source
review, not execution of the downloaded code or its wealth simulator. Monthly
Top10/drop1/cash-budget execution is a disclosed local adaptation, not source
fixed-universe daily portfolio replication. Real performance evidence must
follow hypothesis/config/SignalEngine/backtest/link and actual SQLite bench.

