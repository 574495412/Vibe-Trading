# SEC earnings-category event volume: local native extension

`earnings_event_volume_inputs` owns completed XNYS share-volume windows and
supplies means to Registry `core_earnings_event_volume`. It does not choose a
new event, rank stocks, calculate forward outcomes or simulate an account.

Primary source: Lerman, Livnat and Mendenhall, April 18 2008 working paper,
*The High-Volume Return Premium and Post-Earnings Announcement Drift*,
section 3.2, equation 4 (PDF page 15). The source statistic is mean daily
share volume at sessions -1 through +1 divided by mean volume at -63 through
-8, minus one. Those are 3 and 56 observations; this is neither turnover nor
the whole announcement month's volume. Source direction is positive.

The local adapter deliberately reuses the existing selected original SEC
8-K Item 2.02 event and its acceptance+1h clock. Its day zero is acceptance's
New York calendar date, or the next XNYS session if not a session. This is
not the Compustat initial announcement date. Item 2.02 is not certified as
a particular quarterly earnings release. Legacy `report_date` is a reported
event date and can precede SEC acceptance; it is retained only for audit and
never interpreted as a publication clock. The original four-close selection
must already be known, and the +1 volume close must be completed. Missing
volume or a new blocked event does not fall back to an older event.

The source averages use daily reconstructed nominal share-volume units,
not the source CRSP dataset. All 59 necessary observations must be finite
and nonnegative, with strictly positive reference mean. Entire session grids
must be complete. Any previously known split/nonordinary unit event inside
the 65-session span [-63,+1] excludes the observation. These exclusions use
already cached events, not new dividend/action collection. Ordinary cash
dividends do not enter the statistic or its labels.

The local fixed2022 US495 cohort, monthly decisions, next XNYS month-end
nominal price labels (19-23 sessions) and optional original cash-stock account
differ from the paper's analyst-followed sample, quarter cohorts, matched
abnormal-return portfolios and event-driven holding period. I/B/E/S surprise,
continuous media sentiment/coverage and their joint controls are not present.
Provider current-vintage reconstruction and SEC timestamps cannot certify
historical first-seen feeds. Passing this reader/Registry is not evidence of
predictive power, funded performance, independent validation or deployment.
