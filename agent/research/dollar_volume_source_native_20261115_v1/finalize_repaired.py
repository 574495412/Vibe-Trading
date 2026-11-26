"""Independently reconcile both label bases and seal the actual rejection."""
from datetime import datetime,timezone
from dataclasses import asdict,replace
import os,sqlite3,shutil
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from finalize import HERE,ROOT,read,save,sha,panel

def main():
 assert not(HERE/'evidence_manifest.json').exists()
 p=read(HERE/'protocol.json');old=HERE/'runtime_v3';corrected=HERE/'runtime_price_labels_v1'
 result=read(HERE/'screen_price_results.json');prior=read(HERE/'screen_results.json')
 assert result['total_actual_factor_analysis_calls']==6 and not result['conditional_account_admission']
 assert not result['predictive_gate']and not prior['predictive_gate']and not prior['duplicate']
 assert result['input_coverage_gate']and prior['input_coverage_gate']
 for name,h in read(HERE/'implementation_freeze_v3.json')['owner_and_peer_hashes'].items():assert sha(name)==h,name
 for name,h in read(HERE/'price_label_addendum.json')['files'].items():assert sha(name)==h,name
 raw=panel(old/'raw.csv');labels=panel(corrected/'labels.csv');before=panel(p['inputs']['labels']['path'])
 assert sha(old/'raw.csv')==read(corrected/'basis_verification.json')['native_factor_exposures_sha256']
 amount=panel(old/'monthly_dollar_volume_lag2.csv');base=panel(p['inputs']['baseline']['path'])
 np.testing.assert_allclose(raw,(-np.log(amount)).where(base.notna()),rtol=1e-14,atol=1e-14,equal_nan=True)
 for row in read(HERE/'source_receipts.json'):assert sha(row['path'])==row['sha256']
 price=panel(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv')
 counts=[];cells=0
 for window in read(corrected/'windows.json'):
  start=pd.Timestamp(window['decision']);end=pd.Timestamp(window['end']);valid=labels.loc[start].notna()
  assert int(price.index.get_loc(end)-price.index.get_loc(start))==window['sessions']
  np.testing.assert_allclose(labels.loc[start,valid],(price.loc[end]/price.loc[start]-1).loc[valid],atol=1e-10,rtol=1e-12)
  cells+=int(valid.sum());counts.append(window['sessions'])
 audited={}
 for basis,target,folder,summary in [('original_inherited_total_return',before,old,prior),('corrected_price_return',labels,corrected,result)]:
  parts={}
  for split,subset in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
   analysis=folder/'diagnostics'/split/'analysis';observed=panel(analysis/'ic_series.csv').iloc[:,0];values=[]
   for day in subset:
    a=raw.loc[day];b=target.loc[day];valid=a.notna()&b.notna();assert valid.sum()>=50
    value=float(spearmanr(a[valid],b[valid]).statistic);assert abs(value-observed.loc[day])<1e-12;values.append(value)
   mean=float(np.mean(values));sd=float(np.std(values,ddof=1));s=summary['summaries'][split]
   assert round(mean,6)==s['ic_mean']and round(sd,6)==s['ic_std']and round(mean/sd,4)==s['ir']
   assert round(float(np.mean(np.array(values)>0)),4)==s['ic_positive_ratio']and len(values)==s['ic_count']
   groups=panel(analysis/'group_equity.csv');assert groups.shape==(len(subset),5)and np.isfinite(groups.to_numpy()).all()
   parts[split]=dict(observations=len(values),mean_spearman=mean,group_diagnostic_cells=groups.size)
  audited[basis]=parts
 # Same isolated disabled artifact; fix descriptive metadata via its native
 # store API. Preserve original receipt and no evidence/measurement reruns.
 store=old/'sdm';os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.strategy_store._shared import get_store
 st=get_store();aid=read(old/'sdm_registration.json')['artifact']['id'];a=st.get_artifact(aid)
 assert a.status.value=='disabled'and a.decay_horizon==20
 b=st.update_artifact(replace(a,decay_horizon=21,disabled_reason='Frozen lag2 dollarvolume fails both retained total-return and corrected dividend-excluded price-return predictive gates;no sign/lag/window rescue'))
 assert b.status.value=='disabled'and b.decay_horizon==21
 save(HERE/'registration_metadata_correction.json',dict(reason='Align omitted default20 descriptive decay horizon to Registry21;actual month-end labels19-23 sessions unchanged',before=asdict(a),after=asdict(b),new_analysis_calls=0,new_accounts=0))
 with sqlite3.connect((store/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as source:
  assert source.execute('SELECT count(*) FROM artifacts').fetchone()[0]==1
  assert source.execute("SELECT count(*) FROM artifacts WHERE status='disabled' AND decay_horizon=21").fetchone()[0]==1
  assert source.execute('SELECT count(*) FROM bench_history').fetchone()[0]==0
  with sqlite3.connect(store/'strategy_store_snapshot.db')as target:source.backup(target)
 save(HERE/'independent_verification.json',dict(status='verified_corrected_price_predictive_rejection',audited_native_diagnostics=audited,price_labels_checked=cells,label_sessions_min=min(counts),label_sessions_max=max(counts),peer_comparisons=len(read(old/'deduplication.json')['compared']),actual_prior_total_return_analysis_calls=3,actual_corrected_price_analysis_calls=3,total_actual_analysis_calls=6,new_Registry_definitions=1,disabled_sdm_factors=1,actual_account_attempts=0,actual_bench_rows=0,goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
 save(HERE/'process_receipts.json',dict(source_capture_initial_exit=1,source_freeze_exit=0,tests_initial=dict(session_id=16708,actual_exit_code=0,passed=17),tests_final=dict(session_id=36058,actual_exit_code=0,passed=18),tests_price_labels=dict(session_id=16091,actual_exit_code=0,passed=24),preparations=[dict(session_id=37996,exit_code=1),dict(session_id=46497,exit_code=1),dict(session_id=22024,exit_code=0)],original_finalizer=dict(session_id=25172,exit_code=1,stage='label basis reconciliation before store mutation'),price_label_correction=dict(session_id=13938,exit_code=0),tests_counts_not_additive=True))
 owners=HERE/'owner_sources';owners.mkdir()
 for name in ['agent/backtest/loaders/monthly_dollar_volume.py','agent/backtest/loaders/monthly_dollar_volume.md','agent/backtest/loaders/next_month_price_labels.py','agent/backtest/loaders/next_month_price_labels.md','agent/src/factors/zoo/core/neg_dollar_volume_lag2.py','agent/tests/test_monthly_dollar_volume.py','agent/tests/test_next_month_price_labels.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']:
  dst=owners/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
 (HERE/'README.md').write_text('''# 低成交金额：纠正标签后原生预测检验拒绝

新增1个研究数学定义，完成Registry计算和6次实际factor_analysis：原继承总回报标签3次、纠正为不含现金分红的价格标签3次。**纠正后仍不通过**。新增策略账户、实际bench均为0；没有新资金收益结果。隔离SDM因子已disabled，核心定义保留research，不是有效alpha。

| 不含现金分红的价格标签 | IC均值 | IR | IC为正比例 | 期数 |
|---|---:|---:|---:|---:|
| 全窗口 | -0.030873 | -0.2945 | 35.71% | 42 |
| 前半 | -0.019389 | -0.1726 | 33.33% | 21 |
| 后半 | -0.042356 | -0.4317 | 38.10% | 21 |

原方向、滞后、预测门槛均保留，不按结果反转方向救回。原34.40%年化／19.98%回撤实际账户未改写；50%／25%目标未完成。当前窗口已经观察，不是独立样本外。

## 来源与本地原生扩展

来源OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5。完整阅读归档DolVol.py及其日历滞后辅助源码，2次GET均200且逐个Git blob SHA匹配，3个缓存树／SignalDoc／GPL2文件复用。仅归档阅读，没有执行或导入参考源码。1998原论文未全文读取，不称论文完整复现。

月m因子为负log（月m-2的名义股数成交量总和×该月末名义收盘价），Sign=-1来自冻结SignalDoc。不是逐日成交金额求和、成交量趋势或已有相对成交量。新原生输入模块要求完整XNYS源月份、全月正价格／成交量及无已知非普通事件；新Registry定义消费明确的lag2输入。公共固定2022US495、保守缺值规则和当前版本行情是本地适配，不冒充CRSP全市场或历史首次可得认证。

20477个输入单元通过独立math.fsum核对，313个未知；最大相对求和差4.78e-16以内，低于n×机器精度界。真实未来扰动及截断前缀完全一致。基准资格过滤后每期466–494只；196个可比缓存因子均未达到均值绝对Pearson>0.99的重复阈值，11个覆盖不足的比较跳过，未声称穷尽全Registry。

## 发现并纠正的标签口径错误

原protocol和screen_results将继承标签误标为价格收益。独立审计发现全部20314个有效标签匹配high52的total_return端点，其中5537个不同于名义价格收益，最大差0.0649851。原先源码只证明“与其传入close序列端点一致”，不证明close不含分红。原3次诊断全窗口IC=-0.028786，仍为拒绝；其结果及错误口径标注完整保留，不能作为约定价格收益检验。

在纠正标签及再次分析之前冻结price_label_addendum.json。新增原生next_month_price_labels，使用已有名义收盘价和既有非普通事件掩码，构造实际下一XNYS月末的价格比值，要求持有区间完整有效，排除已知非普通事件跨越；保留原标签可用性掩码。没有分红加回，没有固定21行移位，没有新增分红／公司行动采集。全部20314个纠正标签独立匹配名义价格端点，实际19–23交易日。

特征文件字节未变，同一42日期、495股、原符号和lag2保持不变，实际重新调用3次原生factor_analysis，不改阈值／成本／权重挽救。独立SciPy逐期重算两套各3次IC并核对实际分组诊断文件。分组曲线未包含资金／费用会计，不是扣费策略收益。本次口径纠正不改变此前真实资金账户净值。

## 工程记录与验证

最终24项测试通过（135条既有时区警告）；原17项、18项结果保留，不能相加。首次源码调用遗漏限速参数，在HTTP之前拒绝；随后源码获取成功。准备v1辅助审计不能处理Decimal对象，v2错误要求不同求和顺序逐位相等，v3显式转换float并用标准机器求和误差界；原生公式未变，前两次均未调用Registry或factor_analysis。初版finalize在标签对账拒绝，尚无SDM修改；全部原脚本、日志、冻结及部分目录保留。

SDM默认描述性decay_horizon20因注册未传参而遗漏，已通过原生store API对齐Registry的21，同时保持同一disabled因子；前后回执保留，实际月末标签不是固定21日。SQLite稳定快照保存1个disabled记录、0条bench。

## 宏观方向约束

本轮浏览核对纽约联储作者2018更新：公告前漂移依赖盘中24小时窗口，日线不能精确复现。已有FOMC周期策略已失败，不改名、缩短窗口或调权重重测。连续公司新闻与公布前一致预期缺口仍保留；没有以一般文章语调或模型预测替代。宏观网页未作为新历史交易输入归档。

来源：[冻结DolVol源码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/DolVol.py)、[纽约联储作者更新](https://libertystreeteconomics.newyorkfed.org/2018/11/the-pre-fomc-announcement-drift-more-recent-evidence/)。

证据：protocol.json、price_label_addendum.json、screen_price_results.json、runtime_price_labels_v1/factor_receipts.json、independent_verification.json、process_receipts.json及evidence_manifest.json。完成目录不可覆盖重跑。没有订单、部署、推送或运行服务变更。
''')
 files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='evidence_manifest.json'and x.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}}
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,actual_prior_basis_factor_analysis_calls=3,actual_corrected_basis_factor_analysis_calls=3,new_account_attempts=0,new_actual_benches=0,goal_complete=False))
 print('SEALED_REPAIRED_PRICE_BASIS_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
