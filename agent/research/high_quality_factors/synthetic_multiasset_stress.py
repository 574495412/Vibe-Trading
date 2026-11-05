"""Exercise multiple fractional-share account paths on synthetic data only.

Run from the repository root with the research package on PYTHONPATH. This is
an engineering regression exercise; it reads no market data and establishes no
source provenance, causal availability, liquidity or economic performance.
"""

import numpy as np
import pandas as pd

from research.high_quality_factors.cash_replay import replay_cash_account
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy


def main():
    idx = pd.date_range("2004-01-01 16:00", "2005-04-05 16:00", freq="B", tz="America/New_York")
    names = [f"S{i:02}" for i in range(20)][::-1]
    membership = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in names}, index=idx)
    signals = [idx[i] for i in range(len(idx) - 1)
               if idx[i].year >= 2005 and idx[i].month != idx[i + 1].month]
    actions = pd.DataFrame(columns=["effective_date", "id", "kind", "value", "known_at",
                                    "pay_date", "pay_available_at", "currency"])
    passed = 0
    for seed in range(30):
        rng = np.random.default_rng(seed)
        values = np.exp(np.cumsum(rng.normal(.0002, .02, (len(idx), len(names))), axis=0))
        values *= rng.uniform(1, 100, len(names))
        closes = pd.DataFrame(values, index=idx, columns=names)
        opens = closes * (1 + rng.normal(0, .01, closes.shape))
        scores = momentum_252_21(closes, eligible=membership)
        for benchmark in (False, True):
            account = replay_cash_account(opens, closes, scores, membership, signals,
                                          confirmed_no_corporate_actions_or_delistings=True,
                                          benchmark=benchmark)
            ledger = audit_ledger(account.daily, account.positions, account.orders, account.events,
                                  opens, closes, stock_receivables=account.stock_receivables)
            strategy = audit_strategy(closes, opens, closes, membership, known, scores, account.daily,
                                      account.positions, account.orders, account.selections, account.events,
                                      actions, benchmark=benchmark)
            if ledger["arithmetic"] != "pass" or strategy["strategy_conformance"] != "pass":
                raise AssertionError(f"failed seed={seed}, benchmark={benchmark}")
            passed += 1
    print(f"{passed} synthetic account paths passed replay and both audits")


if __name__ == "__main__":
    main()
