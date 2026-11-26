from datetime import datetime,timezone
from common import HERE,read,save,sha
from backtest.loaders._http import throttled_get
PIN='ee138f80bb9d4658fe3ebf03db9fb100e3f70a50';BASE=f'https://raw.githubusercontent.com/fbertram/TuringTrader/{PIN}/'
urls={'Connors.cs.txt':BASE+'BooksAndPubs/Connors_ShortTermTrading.cs','Momentum_v1.cs.txt':BASE+'TuringTrader.Simulator/Simulator/v1/Indicators/IndicatorsMomentum.cs','Basic_v1.cs.txt':BASE+'TuringTrader.Simulator/Simulator/v1/Indicators/IndicatorsBasic.cs','Trend_v1.cs.txt':BASE+'TuringTrader.Simulator/Simulator/v1/Indicators/IndicatorsTrend.cs','VIX_History.csv':'https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv','VIX_history_page.html':'https://www.cboe.com/tradable_products/vix/vix_historical_data','VIX_methodology.pdf':'https://cdn.cboe.com/resources/indices/Volatility_Index_Methodology_Cboe_Volatility_Index.pdf'}
assert not (HERE/'source_plan.json').exists();save(HERE/'source_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),source_commit=PIN,scope='Pinned published entry/exit rules and indicator seeds;original CBOEVIXOHLCand publication methodology before any research signal/account outcomes',urls=urls,maximum_bytes_each=5000000,no_remote_code_execution=True))
receipts=[]
for name,url in urls.items():
 path=HERE/'runtime/reference'/name;row=dict(url=url,path=str(path),started_at=datetime.now(timezone.utc).isoformat());response=None;body=bytearray()
 try:
  response=throttled_get(url,host_key='connors_vix_sources',min_interval=.5,timeout=30,stream=True)
  for chunk in response.iter_content(65536):
   if len(body)+len(chunk)>5000000:raise ValueError('Source exceeds5MBbounded capture')
   body.extend(chunk)
  path.write_bytes(body);row.update(status=response.status_code,bytes=len(body),sha256=sha(path))
 except Exception as exc:row['error']=str(exc)
 finally:
  if response is not None:response.close()
 row['finished_at']=datetime.now(timezone.utc).isoformat();receipts.append(row);save(HERE/'source_receipts.json',receipts);print(name,row.get('status'),row.get('error',''),flush=True)
