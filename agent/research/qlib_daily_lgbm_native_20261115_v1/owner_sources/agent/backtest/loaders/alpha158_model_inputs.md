# Native Alpha158 model inputs

The public wrappers `monthly_alpha158_inputs` and `daily_alpha158_inputs`
share one feature kernel:154 existing Registry views and4 source raw price
references. The monthly wrapper still requires actual completed XNYS month
ends. The daily wrapper accepts explicitly observed local sessions, including
midmonth, with an exactly aligned contemporaneous Boolean eligibility panel.
Neither wrapper infers membership or fills future qualifications backward.

Nominal OHLC is scaled to the caller's causal share-unit price series. Complete
source windows, positive consistent bars, genuine observed volume and known
nonordinary boundaries retain their existing native rules. Missing VWAP stays
unknown. A typical-price estimate cannot be substituted for actual VWAP.

The functions return float64 frames; the daily research bank explicitly stores
float32 as a separately declared model-input precision adaptation. Its measured
rounding and actual month-end cast parity are recorded before model fitting.
Storage precision is not a new Registry factor or a change to execution quotes.

Input sampling frequency, future label endpoints, model-refit frequency and
portfolio holding/rebalance periods are separate contracts. None of these
feature functions produces a forecast, position, fee or account return.
