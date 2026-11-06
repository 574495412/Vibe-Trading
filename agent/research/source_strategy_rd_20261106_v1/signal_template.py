"""Source-bound complete rules; symbol roles and exchange calendar are inputs."""

import numpy as np
import pandas as pd

MODE = "FABER"


class SignalEngine:
    def generate(self, data_map):
        if MODE == "FIXED":
            return {s: df["allocation_weight"].astype(float) for s, df in data_map.items()}
        if MODE == "TURN":
            return {s: df["turn_next"].astype(float) for s, df in data_map.items()}
        if MODE == "FABER":
            result = {}
            for symbol, frame in data_map.items():
                monthly = frame.loc[frame.month_end.eq(1), "total_return"]
                average = monthly.rolling(10, min_periods=10).mean()
                state = 0.0
                targets = []
                for day, value in monthly.items():
                    mean = average.loc[day]
                    if np.isfinite(mean):
                        if value > mean:
                            state = 1.0
                        elif value < mean:
                            state = 0.0
                    targets.append(state)
                result[symbol] = (
                    pd.Series(targets, index=monthly.index, dtype=float).reindex(frame.index).ffill().fillna(0.0)
                )
            return result
        index = next(iter(data_map.values())).index
        if not all(frame.index.equals(index) for frame in data_map.values()):
            raise ValueError("Cross-asset strategies require a complete common session panel")
        tr = pd.DataFrame({s: df.total_return for s, df in data_map.items()})
        result = pd.DataFrame(0.0, index=index, columns=sorted(data_map))
        if MODE == "PAIRED":
            roles = {s: int(df.selection_role.iloc[0]) for s, df in data_map.items()}
            if len(roles) != 2 or set(roles.values()) != {0, 1}:
                raise ValueError("Paired strategy requires one defensive and one equity role")
            decision = next(iter(data_map.values())).quarter_decision.eq(1)
            for day in index[decision]:
                history = tr.loc[day - pd.Timedelta(days=90) : day]
                if len(history) < 2 or history.isna().any().any():
                    raise ValueError("Missing paired lookback")
                score = (history.iloc[-1] - history.iloc[0]) / history.iloc[-1]
                chosen = sorted(score.index, key=lambda s: (-score[s], roles[s]))[0]
                result.loc[day:, :] = 0.0
                result.loc[day:, chosen] = 1.0
        elif MODE == "INCUMBENT":
            score = (tr.shift(21) / tr.shift(252) - 1) / tr.pct_change(fill_method=None).rolling(
                63, min_periods=63
            ).std(ddof=1)
            decision = next(iter(data_map.values())).month_end.eq(1)
            for day in index[decision]:
                row = score.loc[day]
                if not np.isfinite(row).all():
                    continue  # warm-up only; preflight rejects incomplete evaluation targets
                chosen = sorted(row.index, key=lambda s: (-row[s], s))[:3]
                result.loc[day:, :] = 0.0
                result.loc[day:, chosen] = 0.8 / 3
        else:
            raise ValueError("Unknown source strategy mode")
        return {s: result[s] for s in data_map}
