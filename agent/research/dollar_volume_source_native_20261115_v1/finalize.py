"""Independent readback of actual factor diagnostics, then immutable sealing."""
from datetime import datetime,timezone
from dataclasses import asdict,replace
from pathlib import Path
import hashlib,json,os,shutil,sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
 assert not(HERE/'evidence_manifest.json').exists()
 p=read(HERE/'protocol.json');r=read(HERE/'screen_results.json');out=HERE/'runtime_v3'
 assert r['actual_factor_analysis_calls']==3 and not r['conditional_account_admission']
 assert not r['predictive_gate']and not r['duplicate']and r['input_coverage_gate']
 for item in p['inputs'].values():assert sha(item['path'])==item['sha256']
 for name,h in read(HERE/'implementation_freeze_v3.json')['owner_and_peer_hashes'].items():assert sha(name)==h,name
 receipts=read(HERE/'source_receipts.json')
 for item in receipts:
  assert sha(item['path'])==item['sha256']
  if item['kind']=='new_source':
   raw=Path(item['path']).read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==item['git_blob_sha1']
 raw=panel(out/'raw.csv');y=panel(p['inputs']['labels']['path']);assert raw.index.equals(y.index)and raw.columns.equals(y.columns)
 volume_amount=panel(out/'monthly_dollar_volume_lag2.csv');baseline=panel(p['inputs']['baseline']['path'])
 np.testing.assert_allclose(raw.to_numpy(),(-np.log(volume_amount).where(baseline.notna())).to_numpy(),rtol=1e-14,atol=1e-14,equal_nan=True)
 # Reconcile finite labels to actual next month-end source prices, not a fixed
 # 21-row shift or a separately assumed return series.
 predecessor=read(HERE.parent/'us_momrev_native_20261113_v1/protocol.json')
 price=panel(predecessor['price_path']);days=[];label_cells=0
 for i,day in enumerate(raw.index):
  end=raw.index[i+1]if i+1<len(raw)else pd.Timestamp('2026-09-30')
  valid=y.loc[day].notna();expected=price.loc[end]/price.loc[day]-1
  np.testing.assert_allclose(y.loc[day,valid],expected.loc[valid],atol=1e-10,rtol=1e-12)
  label_cells+=int(valid.sum());days.append(int(price.index.get_loc(end)-price.index.get_loc(day)))
 audited={}
 for split,subset in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
  folder=out/'diagnostics'/split;observed=panel(folder/'analysis/ic_series.csv').iloc[:,0];values=[]
  for day in subset:
   a=raw.loc[day];b=y.loc[day];valid=a.notna()&b.notna();assert valid.sum()>=50
   ic=float(spearmanr(a[valid],b[valid]).statistic);assert abs(ic-observed.loc[day])<1e-12;values.append(ic)
  mean=float(np.mean(values));sd=float(np.std(values,ddof=1));s=r['summaries'][split]
  assert round(mean,6)==s['ic_mean']and round(sd,6)==s['ic_std']and round(mean/sd,4)==s['ir']
  assert round(float(np.mean(np.array(values)>0)),4)==s['ic_positive_ratio']and len(values)==s['ic_count']
  groups=panel(folder/'analysis/group_equity.csv');assert groups.shape==(len(subset),5)and np.isfinite(groups.to_numpy()).all()
  audited[split]=dict(observations=len(values),mean_spearman=mean,group_diagnostic_cells=groups.size)
 # Repair descriptive SDM metadata through its owning API, preserving the
 # original registration receipt and disabled factor. No calculation reruns.
 store=out/'sdm';os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.strategy_store._shared import get_store
 st=get_store();aid=read(out/'sdm_registration.json')['artifact']['id'];before=st.get_artifact(aid)
 assert before.status.value=='disabled'and before.decay_horizon==20
 after=st.update_artifact(replace(before,decay_horizon=21));assert after.status.value=='disabled'and after.decay_horizon==21
 save(HERE/'registration_metadata_correction.json',dict(reason='SdmRegister default20 omitted descriptive decay_horizon;align to Registry21 without changing actual variable month-end labels',before=asdict(before),after=asdict(after),new_factor_calculations=0,new_analysis_calls=0,new_accounts=0))
 with sqlite3.connect((store/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as source:
  assert source.execute('SELECT count(*) FROM artifacts').fetchone()[0]==1
  assert source.execute("SELECT count(*) FROM artifacts WHERE status='disabled' AND decay_horizon=21").fetchone()[0]==1
  assert source.execute('SELECT count(*) FROM bench_history').fetchone()[0]==0
  with sqlite3.connect(store/'strategy_store_snapshot.db')as target:source.backup(target)
 save(HERE/'independent_verification.json',dict(status='verified_predictive_rejection',native_diagnostics=audited,labels_checked=label_cells,label_session_min=min(days),label_session_max=max(days),peer_comparisons=len(read(out/'deduplication.json')['compared']),actual_factor_analysis_calls=3,registered_factors=1,disabled_factors=1,actual_account_attempts=0,actual_bench_rows=0,goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
 owner=HERE/'owner_sources';owner.mkdir()
 for name in ['agent/backtest/loaders/monthly_dollar_volume.py','agent/backtest/loaders/monthly_dollar_volume.md','agent/src/factors/zoo/core/neg_dollar_volume_lag2.py','agent/tests/test_monthly_dollar_volume.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']:
  dst=owner/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
 (HERE/'README.md').write_text('''# Two-month-lag dollar volume: native predictive rejection

新增1个研究定义，完成Registry计算及3次真实factor_analysis（全42期、前21期、后21期），输入覆盖和去重检查通过，但原来源方向的预测门槛失败。因此不进入SignalEngine/账户链；新增实际账户和bench均为0。隔离SDM记录已disabled，核心数学定义保留research，不是新增有效alpha。

| 检验 | IC均值 | IR | IC为正比例 | 期数 |
|---|---:|---:|---:|---:|
| 全窗口 | -0.028786 | -0.2740 | 35.71% | 42 |
| 前半 | -0.017246 | -0.1534 | 33.33% | 21 |
| 后半 | -0.040326 | -0.4092 | 38.10% | 21 |

原方向和两个月滞后在看特征之前冻结，不反转方向或改变窗口挽救。原34.40%年化／19.98%回撤账户保持原样；50%／25%总目标尚未完成。本批没有新的资金收益证据，也没有独立样本外验证。

## 来源、输入与本地扩展

完整阅读归档的OpenSourceAP DolVol.py及其日历滞后辅助源码，commit为9f053398c4995651d822e90d81526d0644c6f3e5，2次GET均200且逐个Git blob SHA匹配；3个缓存树／定义／GPL2文件复用。引用的1998论文未全文读取，不称论文完整复现。原仓库代码仅阅读归档，未执行或导入。

月m因子为负log（月m-2的名义股数成交量总和×该月末名义收盘价）。不是逐日成交金额求和、成交量增长或现有相对成交量。原来源Sign=-1。本地原生加载模块要求完整XNYS源月份、全月正价格／成交量以及无已知非普通事件。使用既有原始股数口径恢复记录和名义价格缓存，未申请新行情、财务、分红或公司行动数据。公共数据、固定2022US495和保守缺值规则是明确适配，不冒充CRSP全市场复现。价格与成交量的历史首次可得仍未认证。

20477个原生输入单元通过独立math.fsum核对，313个未知；实际最大相对求和差4.78e-16以内，低于n×机器精度界。真实未来价格／成交量扰动及截断前缀完全一致。原基准资格过滤后每期466–494只，196个可比缓存因子的均值绝对Pearson均未超过0.99（11个不足覆盖的比较跳过，未声称全Registry穷尽）。

前瞻标签仍是实际下一XNYS月末的价格收益，19–23个交易日，不是固定21日。独立读回全部有效标签与实际价格端点，并用SciPy逐期重算Spearman及汇总，检查原生分组诊断文件。分组诊断不包含完整资金／费用会计，不作为扣费账户收益。

## 保留的工程纠正

首次源码采集在本地参数绑定阶段因遗漏HTTP限速参数失败，尚无HTTP请求；修正后才取源码。首轮准备的辅助审计遇到Parquet Decimal对象，次轮审计又错误要求不同求和次序逐位相同。原脚本、冻结清单、日志和两个部分输出目录全部保留。v3只显式转float并使用标准求和误差界，原生公式／方向／标签／预测阈值未修改；前两轮均未调用Registry特征或factor_analysis。v3进程实际退出0。

测试初次17项通过，补充无两月历史的未知分支后18项通过（135条既有时区警告）。SDM注册遗漏描述性decay_horizon导致默认20，已通过原生store API将同一disabled记录对齐Registry的21，前后回执保留；不改变19–23日标签，不增加注册、诊断或账户次数。SQLite稳定备份为sdm/strategy_store_snapshot.db。

## 宏观方向的源约束

此次另核对纽约联储作者2018更新及原研究定义：公告前漂移是盘中24小时机制，现有日线不能精确复现。已有FOMC周期方案已在原生成本合同下失败，不缩短其窗口或换名称重测。连续公司新闻与公布前一致预期的缺口继续保留，不用一般文章情绪或模型预测替代。

来源：[固定DolVol源码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/DolVol.py)、[纽约联储作者更新](https://libertystreeteconomics.newyorkfed.org/2018/11/the-pre-fomc-announcement-drift-more-recent-evidence/)。宏观网页本轮浏览核对，未作为交易输入或新增历史数据归档。

证据：protocol.json、implementation_freeze_v3.json、screen_results.json、runtime_v3/factor_receipts.json、independent_verification.json、registration_metadata_correction.json、tests_final.log及evidence_manifest.json。完成目录禁止覆盖重跑。
''')
 files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='evidence_manifest.json'and x.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}}
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,new_factor_analysis_calls=3,new_account_attempts=0,new_actual_benches=0,goal_complete=False))
 print('SEALED_REJECTED_DOLLAR_VOLUME',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
