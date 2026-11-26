"""Keep the parent score/rank policy; permit fewer feasible fixed-size slots."""


def build_signal(parent, enabled):
    if not enabled:
        return parent
    marker = "        if len(ranked) < TOP_K:\n            return {}\n"
    if parent.count(marker) != 1:
        raise ValueError("Parent fixed-slot selector contract changed")
    return parent.replace(marker, "")
