# Native FOMC cycle research helpers

`fomc_cycle_at` reads explicit dated schedule versions at an aware cutoff.
Weekdays include exchange holidays. A known upcoming meeting resets the cycle
at day-6; week0=-1..3, week2=9..13, week4=19..23, week6=29..33. Dates beyond
the source range remain UNKNOWN. Annual schedule completeness and the source
meaning must be audited separately; SHA is not historical first-seen proof.

`cycle_stock_targets` uses the supported funded state selector's `opens` and
`positions`. Monthly selection retains TopK/dropout; phase resizes retain
funded notional proportions. Flat re-entry uses the latest explicitly known
monthly ranking. It does not maintain a shadow account or override cash,
settlement, costs, lots, native actions or fills.

Reference: Cieslak/Morse/Vissing-Jorgensen author draft2018-02-12; PeterChan's
2015-03-14 Quantstrat code pinned in the companion study. Reference GPL3+
code is read as evidence, not imported or executed. Source same-close hacks,
SPY total-return data, T-bill excess returns and costs are not native results.
The native adaptation makes completed-close decisions and executes next open.
No cross-sectional factor IC is claimed for a common calendar signal.
