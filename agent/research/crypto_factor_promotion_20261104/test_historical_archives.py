"""Official daily-archive boundary failures; no network or account mutation."""
import calendar
from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest
import zipfile

from research.crypto_factor_promotion_20261104.capture_historical_archives import parse_month


class ArchiveTests(unittest.TestCase):
    def rows(self,month,scale):
        y,m=map(int,month.split('-'));out=[]
        for day in range(1,calendar.monthrange(y,m)[1]+1):
            t=int(datetime(y,m,day,tzinfo=timezone.utc).timestamp())*scale
            out.append([str(t),'10','12','9','11','100',str(t+86400*scale-1),'1050','20','50','525','0'])
        return out

    def parse(self,month,rows,member=None):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'archive.zip'
            with zipfile.ZipFile(path,'w') as z:z.writestr(member or 'BTCUSDT-1d-'+month+'.csv','\n'.join(','.join(r) for r in rows)+'\n')
            return parse_month(path,'BTCUSDT',month)

    def test_leap_month_milliseconds(self):
        bars,_=self.parse('2024-02',self.rows('2024-02',1000))
        self.assertEqual(len(bars),29);self.assertEqual(bars[-1]['date'],'2024-02-29');self.assertEqual(bars[0]['source_time_unit'],'ms')

    def test_microsecond_day_end_is_preserved(self):
        rows=self.rows('2025-01',1_000_000);bars,_=self.parse('2025-01',rows)
        self.assertEqual(bars[0]['source_time_unit'],'us');self.assertEqual(bars[0]['source_close_time'],int(rows[0][6]))

    def test_missing_day_rejected(self):
        rows=self.rows('2025-01',1_000_000);rows.pop(12)
        with self.assertRaises(ValueError):self.parse('2025-01',rows)

    def test_duplicate_day_rejected(self):
        rows=self.rows('2025-01',1_000_000);rows[12]=rows[11][:]
        with self.assertRaises(ValueError):self.parse('2025-01',rows)

    def test_truncated_microsecond_close_rejected(self):
        rows=self.rows('2025-01',1_000_000);rows[0][6]=str(int(rows[0][6])//1000*1000)
        with self.assertRaises(ValueError):self.parse('2025-01',rows)

    def test_missing_or_bad_economic_bar_rejected(self):
        for field,value in [(1,'NaN'),(2,'8'),(5,'0'),(7,'0'),(8,'0')]:
            rows=self.rows('2025-01',1_000_000);rows[0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.parse('2025-01',rows)

    def test_other_symbol_or_path_traversal_member_rejected(self):
        rows=self.rows('2025-01',1_000_000)
        for name in ['ETHUSDT-1d-2025-01.csv','../BTCUSDT-1d-2025-01.csv']:
            with self.subTest(name=name),self.assertRaises(ValueError):self.parse('2025-01',rows,name)


if __name__=='__main__':unittest.main()
