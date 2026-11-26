"""Fixed retrospective buy/hold event calibration; this is not an alpha model."""


class SignalEngine:
    def generate(self,data_map):
        return {symbol:frame["calibration_signal"] for symbol,frame in data_map.items()}

    def select_rebalance_targets(self,scores,held):
        selected = [symbol for symbol,score in scores.items() if score > 0]
        return {symbol:.5/len(selected) for symbol in selected} if selected else {}
