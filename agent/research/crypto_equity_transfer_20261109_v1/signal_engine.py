"""Local daily equity adaptations; no claim of exact NFI or Turtle replication.

The owning native engine shifts these complete close-time targets once and
owns all fills, fees, lot rounding, settlements and corporate actions. Signal
entry anchors below are observed close references, never claimed fill prices.
"""

import numpy as np
import pandas as pd

POLICY = "core"
MARKET = "US"


def rsi(series, period=3):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    result = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    result = result.mask(loss.eq(0) & gain.gt(0), 100)
    return result.mask(loss.eq(0) & gain.eq(0), 50)


def core_weights(data_map):
    symbols = sorted(data_map)
    tr = pd.DataFrame({s: data_map[s].total_return for s in symbols})
    weight = pd.DataFrame({s: data_map[s].allocation_weight for s in symbols})
    if MARKET == "HK" and POLICY not in {"benchmark", "equal"}:
        # Exact preexisting ten-name core: do not fit or reselect a new factor.
        members = [s for s in symbols if data_map[s].core_member.iloc[0] == 1]
        score = (tr[members].shift(21) / tr[members].shift(252) - 1) / tr[members].pct_change(
            fill_method=None
        ).rolling(63, min_periods=63).std(ddof=1)
        weight.loc[:, :] = 0.0
        monthly = data_map[symbols[0]].month_end.eq(1)
        for day in tr.index[monthly]:
            row = score.loc[day]
            if not np.isfinite(row).all():
                continue
            chosen = sorted(members, key=lambda s: (-row[s], s))[:3]
            weight.loc[day, chosen] = 0.8 / 3
        weight = weight.where(monthly, np.nan).ffill().fillna(0.0)
    return weight


class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols = sorted(data_map)
        index = pd.DatetimeIndex(sorted(set().union(*(set(f.index) for f in data_map.values()))))
        if not all(frame.index.equals(index) for frame in data_map.values()):
            raise ValueError("This frozen ETF/ten-stock experiment requires complete common sessions")
        weights = core_weights(data_map)
        result = pd.DataFrame(0.0, index=index, columns=symbols)
        if POLICY in {"core", "benchmark", "equal"}:
            # Apply initial targets only at the declared observation clock;
            # no hypothetical positions or trades inherited from warm-up.
            start = data_map[symbols[0]].active.eq(1)
            result.loc[start] = weights.loc[start]
            return result
        for symbol in symbols:
            frame = data_map[symbol]
            price = frame.total_return
            ratio = price / frame.close
            high, low = frame.high * ratio, frame.low * ratio
            ema200 = price.ewm(span=200, adjust=False, min_periods=200).mean()
            weekly = price.resample("W-FRI").last()
            weekly_ema = weekly.ewm(span=40, adjust=False, min_periods=40).mean()
            weekly_trend = (weekly > weekly_ema).reindex(index, method="ffill", fill_value=False)
            oscillator = rsi(price)
            channel_high = high.rolling(55, min_periods=55).max().shift(1)
            channel_low = low.rolling(20, min_periods=20).min().shift(1)
            true_range = pd.concat([high - low, (high - price.shift(1)).abs(),
                                    (low - price.shift(1)).abs()], axis=1).max(axis=1)
            atr = true_range.rolling(20, min_periods=20).mean()
            holding, anchor, entry_atr, age = False, np.nan, np.nan, 0
            for i, day in enumerate(index):
                value = price.iloc[i]
                eligible = frame.active.iloc[i] == 1 and weights.at[day, symbol] > 0
                if not eligible or not np.isfinite(value):
                    holding, age = False, 0
                    continue
                if holding:
                    age += 1
                    if POLICY == "pullback":
                        exit_now = (oscillator.iloc[i] > 70 or value < ema200.iloc[i]
                                    or value <= anchor * 0.92 or age >= 21)
                    elif POLICY == "breakout":
                        exit_now = value < channel_low.iloc[i] or value <= anchor - 2 * entry_atr
                    else:
                        raise ValueError("Unknown policy")
                    if exit_now:
                        holding = False
                        continue  # no same-close exit/reentry
                else:
                    if POLICY == "pullback":
                        enter = (value > ema200.iloc[i] and weekly_trend.iloc[i]
                                 and oscillator.iloc[i] < 20)
                    elif POLICY == "breakout":
                        enter = (value > channel_high.iloc[i] and i > 0
                                 and price.iloc[i - 1] <= channel_high.iloc[i - 1]
                                 and np.isfinite(atr.iloc[i]) and atr.iloc[i] > 0)
                    else:
                        raise ValueError("Unknown policy")
                    if enter:
                        holding, anchor, entry_atr, age = True, value, atr.iloc[i], 0
                if holding:
                    result.at[day, symbol] = weights.at[day, symbol]
        return result

    def generate(self, data_map):
        targets = self.generate_target_panel(data_map)
        return {symbol: targets[symbol].reindex(frame.index) for symbol, frame in data_map.items()}
