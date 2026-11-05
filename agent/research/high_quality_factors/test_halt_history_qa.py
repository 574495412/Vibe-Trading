import unittest
from research.high_quality_factors.halt_history_qa import profile, official_sivb

class HaltHistoryQA(unittest.TestCase):
    def row(self, **kwargs):
        base = dict(symbol='ABC', halt_date='2023-01-03', halt_time='09:30:00', halt_ms='',
                    resume_date='', resume_trade_time='', ingested_at='2026-08-08T04:28:24', fuentes='nyse')
        base.update(kwargs)
        return base

    def test_intraday_halts_and_duplicate_keys_are_distinguished(self):
        result = profile([self.row(), self.row(halt_time='10:00:00'), self.row(symbol=' abc ')], 2023)
        self.assertEqual(result['unique_candidate_keys'], 2)
        self.assertEqual(result['duplicate_candidate_keys'], 1)
        self.assertEqual(result['rows_with_duplicate_candidate_key'], 2)

    def test_missing_and_after_are_not_confused(self):
        result = profile([self.row(), self.row(halt_time='11:00:00', resume_date='2023-01-04', resume_trade_time='09:30:00')], 2023)
        self.assertEqual(result['checks']['missing_resume_trade_time'], 1)
        self.assertEqual(result['checks']['resume_date_after_halt_date'], 1)
        self.assertEqual(result['checks']['ingested_after_halt_day'], 2)

    def test_invalid_halt_and_wrong_year_are_observed(self):
        result = profile([self.row(halt_time='bad'), self.row(halt_date='2022-01-03')], 2023)
        self.assertEqual(result['checks']['invalid_halt_time'], 1)
        self.assertEqual(result['checks']['wrong_partition_year'], 1)

    def test_duplicate_official_items_rejected(self):
        xml = b'<rss xmlns:n="http://www.nasdaqtrader.com/"><channel><item><n:IssueSymbol>SIVB</n:IssueSymbol></item><item><n:IssueSymbol>SIVB</n:IssueSymbol></item></channel></rss>'
        with self.assertRaises(ValueError): official_sivb(xml)

if __name__ == '__main__': unittest.main()
