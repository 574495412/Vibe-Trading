# Published monthly momentum comparison

Different public long-short aggregates; not the candidate, a funded account, or independent OOS. Both may use overlapping CRSP data, and neither is an independent source-level replication. Vintage overlap is not identical-source proof. Costs are unknown.

OpenSourceAP's portfolio uses equal stock weights, 10% extreme groups and a three-month signal update period. French MOM uses value-weighted portfolios, 30/70 NYSE breakpoints and monthly 2×3 size/momentum sorts. Their signals, constituents and source versions may also differ; no observed difference is attributed to any one of these features. The difference column is OpenSourceAP minus French in percentage points per month, including the 2022–2025 row.

| Window | Paired / expected | French 12× mean % | OpenSourceAP 12× mean % | Mean difference pp/month | Pearson r | Sign agreement |
|---|---:|---:|---:|---:|---:|---:|
| all | 252 / 252 | 1.3567 | 12.2095 | 0.9044 | 0.6915 | 0.7302 |
| 2005-2017 | 156 / 156 | 0.7362 | 5.5892 | 0.4044 | 0.8042 | 0.7821 |
| 2018-2021 | 48 / 48 | 1.3025 | 2.2204 | 0.0765 | 0.6933 | 0.7292 |
| 2022-2025 | 48 / 48 | 3.4275 | 43.7149 | 3.3573 | 0.4524 | 0.5625 |
| 2005 | 12 / 12 | 14.1100 | 33.1333 | 1.5853 | 0.4890 | 0.7500 |
| 2006 | 12 / 12 | -6.3900 | -4.0925 | 0.1915 | 0.5727 | 0.8333 |
| 2007 | 12 / 12 | 21.4500 | 37.5875 | 1.3448 | 0.6425 | 0.6667 |
| 2008 | 12 / 12 | 19.6800 | 27.3069 | 0.6356 | 0.6918 | 0.7500 |
| 2009 | 12 / 12 | -64.7300 | -127.0169 | -5.1906 | 0.8339 | 0.9167 |
| 2010 | 12 / 12 | 6.5500 | 15.9375 | 0.7823 | 0.6527 | 0.7500 |
| 2011 | 12 / 12 | 8.0900 | 34.7798 | 2.2241 | 0.6951 | 0.6667 |
| 2012 | 12 / 12 | -0.6400 | 8.3074 | 0.7456 | 0.8022 | 0.7500 |
| 2013 | 12 / 12 | 5.4300 | 11.7965 | 0.5305 | 0.1804 | 0.7500 |
| 2014 | 12 / 12 | 0.9200 | 10.2530 | 0.7778 | 0.2464 | 0.6667 |
| 2015 | 12 / 12 | 20.5700 | 22.9743 | 0.2004 | 0.9544 | 1.0000 |
| 2016 | 12 / 12 | -19.3700 | -8.7114 | 0.8882 | 0.7354 | 0.7500 |
| 2017 | 12 / 12 | 3.9000 | 10.4035 | 0.5420 | 0.7949 | 0.9167 |
| 2018 | 12 / 12 | 10.6500 | 35.6298 | 2.0816 | 0.4491 | 0.7500 |
| 2019 | 12 / 12 | -4.2800 | 8.5456 | 1.0688 | 0.7825 | 0.5833 |
| 2020 | 12 / 12 | 0.9900 | -44.2427 | -3.7694 | 0.8543 | 0.8333 |
| 2021 | 12 / 12 | -2.1500 | 8.9488 | 0.9249 | 0.5145 | 0.7500 |
| 2022 | 12 / 12 | 19.0300 | 68.4911 | 4.1218 | 0.2237 | 0.5000 |
| 2023 | 12 / 12 | -20.9700 | 32.2683 | 4.4365 | 0.8374 | 0.7500 |
| 2024 | 12 / 12 | 17.4200 | 31.0364 | 1.1347 | 0.3260 | 0.5833 |
| 2025 | 12 / 12 | -1.7700 | 43.0639 | 3.7362 | -0.3318 | 0.4167 |

Largest absolute monthly differences (OpenSourceAP minus French):

| Month | French % | OpenSourceAP % | Difference pp |
|---|---:|---:|---:|
| 2024-12 | -0.3000 | -23.5430 | -23.2430 |
| 2009-01 | -2.1600 | -22.5361 | -20.3761 |
| 2023-01 | -16.2100 | -36.0187 | -19.8087 |
| 2025-12 | -2.4000 | 17.2621 | 19.6621 |
| 2009-08 | -9.1100 | -25.4053 | -16.2953 |
| 2023-03 | -2.3800 | 12.4267 | 14.8067 |
| 2008-12 | -5.0800 | 8.6669 | 13.7469 |
| 2009-03 | -11.8000 | -25.2027 | -13.4027 |
| 2025-01 | 1.0100 | 13.8386 | 12.8286 |
| 2023-12 | -5.5000 | 6.9637 | 12.4637 |

The annualized figures are 12 times monthly arithmetic means, not CAGR or net returns. Pearson and sign agreement are descriptive only. The JSON receipt preserves every month and the 10 largest absolute differences; no difference is attributed to a specific cause. See [protocol](MOMENTUM_PUBLISHER_COMPARISON_PROTOCOL.md) for source and construction boundaries.

Reproduce offline using pandas and PyArrow: `PYTHONPATH=agent python agent/research/high_quality_factors/momentum_publisher_comparison.py`. Input hashes are verified first.
