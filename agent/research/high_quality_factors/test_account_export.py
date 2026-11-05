"""Parquet must preserve the typed hash of mixed-merger cash/stock claims."""
import io

import numpy as np
import pandas as pd

from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.research_runner import _frame_hash
from research.high_quality_factors.test_mixed_merger import data, run


def test_mixed_merger_event_and_claim_ledger_roundtrip():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    action = CorporateAction("OLD", "mixed_merger", days[3], days[2], 40.0, days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=9, minutes=30),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    account = run(days, prices, scores, eligible, [action])
    assert set(account.events.kind) >= {"mixed_merger", "cash_payment", "stock_delivery"}
    for name in ("daily", "positions", "orders", "events", "stock_receivables"):
        frame = getattr(account, name)
        data_buffer = io.BytesIO()
        frame.to_parquet(data_buffer, engine="pyarrow", index=None)
        data_buffer.seek(0)
        assert _frame_hash(pd.read_parquet(data_buffer, engine="pyarrow")) == _frame_hash(frame)
