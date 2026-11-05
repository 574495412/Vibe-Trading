"""Boundary tests; these do not provide economic validation."""
from datetime import datetime, timedelta, timezone
import unittest

from observer import DAY_MS, decision_times, quote_cost, score_daily


class ObserverBoundaryTests(unittest.TestCase):
    def candles(self):
        start = datetime(2026, 10, 6, tzinfo=timezone.utc)
        rows = []
        for i in range(30):
            time = int((start + timedelta(days=i)).timestamp() * 1000)
            close = str(100 + i)
            rows.append([time, close, close, close, close, "1", time + DAY_MS - 1])
        return rows

    def test_incomplete_future_candle_cannot_change_score(self):
        rows = self.candles()
        captured = datetime(2026, 11, 4, 14, tzinfo=timezone.utc)
        original = score_daily(rows, captured)
        rows[-1][1:6] = ["999999"] * 5
        self.assertEqual(original, score_daily(rows, captured))
        self.assertEqual(original["excluded_incomplete_candles"], 1)
        self.assertEqual(original["last_completed_day"], "2026-11-03")

    def test_missing_intervening_day_is_not_bridged(self):
        rows = self.candles()
        del rows[12]
        with self.assertRaisesRegex(ValueError, "missing completed"):
            score_daily(rows, datetime(2026, 11, 4, 14, tzinfo=timezone.utc))

    def test_duplicate_or_invalid_complete_day_is_rejected(self):
        rows = self.candles()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            score_daily(rows + [rows[5]], datetime(2026, 11, 4, 14, tzinfo=timezone.utc))
        rows[4][3] = "-1"
        with self.assertRaisesRegex(ValueError, "invalid completed"):
            score_daily(rows, datetime(2026, 11, 4, 14, tzinfo=timezone.utc))

    def test_late_capture_cannot_seal_past_monday_forecast(self):
        late = datetime(2026, 11, 9, 0, 6, 1, tzinfo=timezone.utc)
        valid, next_day = decision_times(late, late + timedelta(seconds=1))
        self.assertFalse(valid)
        self.assertEqual(next_day, "2026-11-16T00:05:00+00:00")
        on_time = datetime(2026, 11, 9, 0, 5, 1, tzinfo=timezone.utc)
        self.assertTrue(decision_times(on_time, on_time + timedelta(seconds=2))[0])
        self.assertFalse(decision_times(on_time, on_time + timedelta(seconds=2),
                                       generated=on_time + timedelta(minutes=1))[0])

    def test_insufficient_book_does_not_claim_a_fill(self):
        result = quote_cost({"bids": [["99", ".01"]], "asks": [["101", ".01"]]})
        self.assertEqual(result["estimates"]["buy"]["status"], "UNKNOWN_INSUFFICIENT_DISPLAYED_DEPTH")
        self.assertEqual(result["estimates"]["sell"]["status"], "UNKNOWN_INSUFFICIENT_DISPLAYED_DEPTH")


if __name__ == "__main__":
    unittest.main()
