# French published long-only momentum reference

Published aggregate, not the frozen candidate or a funded account. The comparator equally weights decile portfolios, not stocks; transaction costs are unknown.

| Window | Complete months | Winner 12× mean % | Comparator 12× mean % | Difference pp/month | Winner higher % |
|---|---:|---:|---:|---:|---:|
| 2005-2017 | 156/156 | 9.5023 | 10.9218 | -0.1183 | 51.9231 |
| 2018-2021 | 48/48 | 20.4425 | 17.7767 | 0.2221 | 56.2500 |
| 2022-2025 | 48/48 | 7.2300 | 4.1303 | 0.2583 | 58.3333 |
| 2005 | 12/12 | 16.3100 | 6.7870 | 0.7936 | 66.6667 |
| 2006 | 12/12 | 14.9100 | 16.3830 | -0.1227 | 41.6667 |
| 2007 | 12/12 | 8.9100 | -3.7970 | 1.0589 | 66.6667 |
| 2008 | 12/12 | -54.6900 | -50.2250 | -0.3721 | 41.6667 |
| 2009 | 12/12 | 15.4200 | 54.6750 | -3.2713 | 33.3333 |
| 2010 | 12/12 | 35.4700 | 28.5810 | 0.5741 | 58.3333 |
| 2011 | 12/12 | -6.5000 | -4.5680 | -0.1610 | 41.6667 |
| 2012 | 12/12 | 22.6700 | 18.5960 | 0.3395 | 75.0000 |
| 2013 | 12/12 | 46.0200 | 38.4190 | 0.6334 | 66.6667 |
| 2014 | 12/12 | 1.6200 | 6.2390 | -0.3849 | 50.0000 |
| 2015 | 12/12 | -1.2800 | -4.9740 | 0.3078 | 58.3333 |
| 2016 | 12/12 | 6.4900 | 19.7100 | -1.1017 | 25.0000 |
| 2017 | 12/12 | 18.1800 | 16.1570 | 0.1686 | 50.0000 |
| 2018 | 12/12 | -7.0700 | -12.8040 | 0.4778 | 58.3333 |
| 2019 | 12/12 | 25.3900 | 21.9760 | 0.2845 | 66.6667 |
| 2020 | 12/12 | 46.8900 | 36.9440 | 0.8288 | 66.6667 |
| 2021 | 12/12 | 16.5600 | 24.9910 | -0.7026 | 33.3333 |
| 2022 | 12/12 | -9.7700 | -19.0350 | 0.7721 | 66.6667 |
| 2023 | 12/12 | 12.0200 | 13.7580 | -0.1448 | 66.6667 |
| 2024 | 12/12 | 17.3000 | 12.3230 | 0.4148 | 50.0000 |
| 2025 | 12/12 | 9.3700 | 9.4750 | -0.0088 | 50.0000 |

Annualized arithmetic means are twelve times observed monthly averages, not CAGR or net returns. Incomplete months and all underlying values are in the JSON receipt. The 2022–2025 period is not independent out-of-sample evidence for these published portfolios.

Reproduce offline: `python agent/research/high_quality_factors/french_long_only_reference.py`. See the [frozen protocol](FRENCH_LONG_ONLY_REFERENCE_PROTOCOL.md) for construction differences and evidence limits.
