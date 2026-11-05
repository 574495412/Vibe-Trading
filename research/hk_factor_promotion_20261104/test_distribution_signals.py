"""Known stock-distribution boundaries; no network calls."""
import json
from pathlib import Path
import tempfile
import unittest

import pandas as pd
from distribution_signal_audit import gross_index, child_frames, check_boundary


class DistributionTests(unittest.TestCase):
    def frame(self):
        return pd.DataFrame({'close':[100.,90.,99.],'dividend':[0.,0.,0.],
                             'valid':[True,True,True]}, index=pd.date_range('2023-01-03',periods=3))

    def test_gross_economic_value_is_not_parent_cash(self):
        frame=self.frame();before=frame.copy(deep=True)
        result=gross_index(frame,{frame.index[1]:10.})
        self.assertEqual(result.tolist(),[100.,100.,110.])
        pd.testing.assert_frame_equal(frame,before)
        self.assertEqual(gross_index(frame,{}).tolist(),[100.,90.,99.])

    def test_unknown_child_value_rejected(self):
        frame=self.frame()
        for value in [float('nan'),float('inf'),-1.]:
            with self.subTest(value=value),self.assertRaises(ValueError):gross_index(frame,{frame.index[1]:value})

    def test_unknown_parent_boundary_rejected(self):
        frame=self.frame();frame.loc[frame.index[1],'valid']=False
        with self.assertRaises(ValueError):gross_index(frame,{frame.index[1]:10.})

    def test_no_predistribution_reference_is_rejected(self):
        frame=self.frame()
        with self.assertRaises(ValueError):gross_index(frame,{frame.index[0]:10.})
        frame.loc[frame.index[0],'valid']=False
        with self.assertRaises(ValueError):gross_index(frame,{frame.index[1]:10.})

    def test_gap_is_not_filled_and_resets_segment(self):
        frame=self.frame();frame.loc[frame.index[1],'valid']=False
        values=gross_index(frame,{})
        self.assertTrue(pd.isna(values.iloc[1]));self.assertEqual(values.iloc[2],100.)

    def test_unmapped_event_and_prefix(self):
        frame=self.frame()
        with self.assertRaises(ValueError):gross_index(frame,{pd.Timestamp('2024-01-01'):10.})
        full=gross_index(frame,{frame.index[1]:10.})
        prefix=gross_index(frame.iloc[:2],{frame.index[1]:10.})
        pd.testing.assert_series_equal(full.iloc[:2],prefix)

    def test_receipt_json_is_not_market_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);raw=root/'raw';raw.mkdir()
            (raw/'3690.HK_tencent_2023.json').write_text(json.dumps({'code':0,'data':{'hk03690':{'day':[['2023-01-05','188.8','190.8','195.6','187.2','100']]}}}))
            (raw/'3690.HK_tencent_2023.json.receipt.json').write_text('{"http_status":200}')
            y={'meta':{'symbol':'3690.HK','currency':'HKD','exchangeName':'HKG'},'timestamp':[1672882200],
               'indicators':{'quote':[{'open':[188.8],'close':[190.8],'high':[195.6],'low':[187.2],'volume':[100]}]}}
            (raw/'3690.HK_yahoo.json').write_text(json.dumps({'chart':{'result':[y]}}))
            t,yp,_=child_frames(root,'3690.HK');self.assertEqual(len(t),1)
            self.assertEqual(check_boundary(t,yp,'2023-01-05')['max_price_difference_hkd'],0)
            yp.loc['2023-01-05','close']+=1
            with self.assertRaises(ValueError):check_boundary(t,yp,'2023-01-05')


if __name__=='__main__':unittest.main()
