class SignalEngine:
    def generate(self, data_map):
        return {s: f.active.astype(float) * (1.0 if s == '2800.HK' else 0.0) for s, f in data_map.items()}
