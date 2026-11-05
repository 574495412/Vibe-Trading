# BTC/ETH 28-day prospective evidence collector

Frozen 2026-11-04 before any subsequent scheduled weekly decision or outcome.
This work preserves the original BTC/ETH 28-day spot rule. The previously
rejected volatility-budget and weekday-ensemble experiments are not repeated.

The existing historical evidence has already been viewed. This collector does
not convert it into independent out-of-sample evidence or promote the strategy.
The user's promotion criterion is cost-aware out-of-sample validation followed
by simulation. Current stage is `PROSPECTIVE_OBSERVATION_ONLY`, not an activated
paper strategy. There are no exchange account credentials or order endpoints.

## Fixed rule

- Market: Binance BTCUSDT and ETHUSDT spot, long only, no borrowing.
- Signal: latest completed UTC day close / close 28 calendar days earlier - 1.
  Require all 29 intervening daily labels, positive finite OHLC, positive volume,
  consistent high/low, and exact day-end timestamps. Unknown data stay unknown.
- Scheduled formation: Monday 00:05 UTC. Positive signal gives 40% per asset;
  otherwise zero; residual is USDT cash. No weekday or parameter selection.
- This collector may seal a scheduled forecast only from a live capture whose
  entire collection window lies Monday 00:05 through 00:06 UTC. A missed window
  remains missed; later historical candles cannot backdate a live forecast.
  The actual forecast generation must also be no later than 00:06:00 UTC;
  persist the scheduled time and actual generated time separately. A capture
  from the valid window processed after its deadline cannot be sealed later.
- Ordinary captures report current scores as observations, never as a scheduled
  strategy decision. The first prospective scheduled formation after this
  registration is 2026-11-09 00:05 UTC (2026-11-09 08:05 Asia/Shanghai).
- The old historical replay used next UTC day's open as execution proxy. This
  collector places no paper or real order. Any future executable paper adapter
  must preserve the signal/quantity timing and separately freeze its fill model.

## Contemporary source and cost evidence

Use the public, read-only Binance MCP tools or the official standalone REST market-data base
`https://data-api.binance.vision/api/v3/` for daily klines, current exchange
rules, best bid/ask and a 100-level depth snapshot for each symbol. Persist the
complete returned payload, request, explicit transport and local UTC request/receipt timestamps;
record hashes. Local collection times are not exchange publication timestamps.
Keep the current incomplete daily candle in raw evidence but exclude it from
signals. Public market data do not authenticate actual fills or queue priority.

The Binance public fee page https://www.binance.com/en/fee/trading, checked on
2026-11-04, reports regular-user spot maker/taker 0.100% / 0.100% before BNB
discounts. Retain that source as a public schedule observation, not an
account-specific quote. Baseline hypothetical taker fee remains 10 bp per side;
stress is 20 bp. A displayed book's spread and 400-USDT depth-weighted costs are
recorded separately, not replaced by the historical fixed 3 bp slippage model.
Unavailable or insufficient depth yields UNKNOWN, never a guaranteed fill.

## State and evidence boundaries

The independent state has reference cash 1,000 USDT, zero positions and zero
paper/real orders. It is an observation ledger, not the old account continued
from a fabricated position. Append-only captures and snapshots preserve prior
records; hashes bind bytes but do not provide a trusted external timestamp.
No service, scheduled automation, trading engine or background process is
started by the collector.

The report's original v36 forecast and its nine-file seal are not present in
the searched local repositories or Downloads. Its 2026-11-05 00:00 UTC exit must
not be reconstructed from a different newly chosen universe or score. Restoring
that exact forecast/registration is required to resume it as v36. The present
spot collector is a separate source of prospective evidence.
