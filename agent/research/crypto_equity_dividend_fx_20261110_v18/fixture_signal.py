class SignalEngine:
    def generate(self, data_map):
        return {s: f.allocation_weight for s, f in data_map.items()}
