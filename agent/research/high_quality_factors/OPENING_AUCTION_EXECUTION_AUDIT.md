# Next-open cash sizing: exchange mechanics and research-model boundary

Checked 2026-11-03 (Asia/Shanghai). **Research execution assumption only;
real fills, broker support and economic admission are UNKNOWN.** This note does
not change the frozen hypothesis, fee schedule, account implementation or
acceptance thresholds. The example below is synthetic and its returns are not
evidence about the factor.

## What the replay assumes

At the signal close the existing `cash_replay.py` fixes requested position
quantities. On the following session it executes eligible sells at their
supplied opening prices, computes available cash after the 10 bp sell charge,
and scales the requested buys using the **supplied opening prices of all
executable buys**, including the 10 bp buy charge. The scaled buys are then
recorded at those same opening prices. This preserves the declared no-borrow
arithmetic and is the frozen research fill convention. The selection signal
is not recomputed from the next open.

The sequence is not, by itself, evidence that an order submitted in advance
could obtain those fills. In particular, a historical daily open can be an
opening-auction outcome; observing the final opening price, the completed
sell proceeds and all buy prices is not equivalent to possessing that
information before orders were entered. The model does not establish broker
order acceptance, buying-power treatment, auction allocations, simultaneous
funding, queue/partial fills or routing. Its fixed 10 bp research cost is not
a demonstrated bound on those differences.

## Exchange evidence and its scope

For the currently published Nasdaq rules, a market-on-open order is an
opening-cross-only order; the rule specifies an entry deadline immediately
before 9:28 ET, with cancellation/modification limited before 9:25 ET.
See [Nasdaq Equity 4, Rule 4702(b)(8)](https://listingcenter.nasdaq.com/rulebook/nasdaq/rules/nasdaq-equity-4).
Nasdaq's [Opening and Closing Cross FAQ](https://www.nasdaqtrader.com/content/ProductsServices/Trading/Crosses/openclose_faqs.pdf)
describes indicative prices before the cross and the official opening price
distributed to the consolidated tape after the cross. Indicative prices are
not proof of the final prices or allocations. Nasdaq also supports other
order types and pre-open trading; this example does not assert that every
possible broker, routed order, venue, security or special delayed opening has
identical mechanics.

The primary documents describe the rules visible when checked; the FAQ and
rule page do not establish that each cutoff applied unchanged in every year
of 2005–2025. Nasdaq's [2021 opening-cross change notice](https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2021-6)
itself shows that rules can change. Historical tests require rules appropriate
to each venue and date, and broker/account-specific evidence.

## Fixed arithmetic example

Using the existing `replay_cash_account` with USD 1,000,000 initial cash,
two securities, fractional shares and the frozen 10 bp each-side charge:
on 2023-01-31 the synthetic signal selects A. A opens and closes at $100;
the account fills 9,990.009990 shares on 2023-02-01. At 2023-02-28 close,
both A and B are $100 and the synthetic signal rotates fully from A to B.
The next-open order requests are identical in both cases: sell
9,990.009990 A shares and buy 9,990.009990 B shares. A's next open is $100
in both cases. The only changed input is B's next open:

| B next open | Net A sale proceeds | B shares recorded as filled | B purchase cost incl. 10 bp |
| ---: | ---: | ---: | ---: |
| $100 | $998,001.998002 | 9,970.049930 | $998,001.998002 |
| $200 | $998,001.998002 | 4,985.024965 | $998,001.998002 |

Thus the same prior-close requested buy quantity produces different
cash-limited fill quantities as a function of the later opening price. The
numbers follow the code's `min(1, available_cash / requested_buy_cost)` rule;
they do not show what any particular broker would have accepted or executed.
Orders may coincidentally fill at these quantities, and other brokerage or
auction arrangements could differ, but an executable mechanism obtaining
these exact fills has not been demonstrated. The four-row calendar below is
deliberately abbreviated for arithmetic illustration, not a valid full-period
calendar or factor backtest.

```sh
PYTHONPATH=agent python - <<'PY'
import pandas as pd
from research.high_quality_factors.cash_replay import replay_cash_account

idx = pd.DatetimeIndex(['2023-01-31 16:00', '2023-02-01 16:00',
                        '2023-02-28 16:00', '2023-03-01 16:00'],
                       tz='America/New_York')
close = pd.DataFrame(100., index=idx, columns=['A', 'B'])
eligible = pd.DataFrame(True, index=idx, columns=['A', 'B'])
scores = pd.DataFrame([[1., -1.], [float('nan'), float('nan')],
                       [-1., 1.], [float('nan'), float('nan')]],
                      index=idx, columns=['A', 'B'])
for opening_b in (100., 200.):
    opens = close.copy()
    opens.loc[idx[3], 'B'] = opening_b
    result = replay_cash_account(opens, close, scores, eligible, [idx[0], idx[2]],
                                confirmed_no_corporate_actions_or_delistings=True)
    print('B open', opening_b)
    print(result.orders.to_string(index=False))
PY
```

An execution-ready promotion would require a separately specified and frozen
broker/venue order protocol, evidence of order acceptance and buying-power
rules, auction/continuous execution and partial fills, and an independently
audited costed account under that protocol. Do not infer those properties
from this example or retroactively change the current candidate's contract.
