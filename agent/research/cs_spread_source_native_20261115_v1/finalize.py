"""Read back native evidence, independently reconcile IC, and seal rejection."""
from dataclasses import asdict
from datetime import datetime,timezone
import shutil,sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from prepare import HERE,ROOT,read,save,sha,panel
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json');result=read(HERE/'screen_results.json');out=HERE/'runtime'
    assert result['actual_factor_analysis_calls']==3 and not result['conditional_account_admission']
    assert result['input_coverage_gate']and not result['duplicate']and not result['predictive_gate']
    for row in p['inputs'].values():assert sha(row['path'])==row['sha256']
    for group,file in [('owner_and_peer_hashes','implementation_freeze.json'),('owner_hashes','pre_analysis_interface_correction.json')]:
        for name,digest in read(HERE/file)[group].items():assert sha(name)==digest,name
    for row in read(HERE/'source_receipts.json'):assert sha(row['path'])==row['sha256']
    raw=panel(out/'raw.csv');estimated=panel(out/'estimated_spread.csv');baseline=panel(p['inputs']['baseline']['path']);labels=panel(p['inputs']['labels']['path'])
    pd.testing.assert_frame_equal(raw,estimated.where(baseline.notna()),check_exact=True)
    price=panel(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv')
    days=[];label_cells=0
    for i,day in enumerate(raw.index):
        end=raw.index[i+1]if i+1<len(raw.index)else pd.Timestamp('2026-09-30');valid=labels.loc[day].notna()
        np.testing.assert_allclose(labels.loc[day,valid],(price.loc[end]/price.loc[day]-1).loc[valid],atol=1e-10,rtol=1e-12)
        label_cells+=int(valid.sum());days.append(int(price.index.get_loc(end)-price.index.get_loc(day)))
    audited={}
    for split,subset in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
        folder=out/'diagnostics'/split;observed=panel(folder/'analysis/ic_series.csv').iloc[:,0];values=[]
        for day in subset:
            a=raw.loc[day];b=labels.loc[day];valid=a.notna()&b.notna();assert valid.sum()>=50
            value=float(spearmanr(a[valid],b[valid]).statistic);assert abs(value-observed.loc[day])<1e-12;values.append(value)
        mean=float(np.mean(values));sd=float(np.std(values,ddof=1));s=result['summaries'][split]
        assert round(mean,6)==s['ic_mean']and round(sd,6)==s['ic_std']and round(mean/sd,4)==s['ir']
        assert round(float(np.mean(np.array(values)>0)),4)==s['ic_positive_ratio']and len(values)==s['ic_count']
        groups=panel(folder/'analysis/group_equity.csv');assert groups.shape==(len(subset),5)and np.isfinite(groups.to_numpy()).all()
        audited[split]=dict(observations=len(values),independent_mean_spearman=mean,group_diagnostic_cells=groups.size)
    store=out/'sdm';aid=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((store/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as source:
        assert source.execute('SELECT count(*) FROM artifacts').fetchone()[0]==1
        assert source.execute("SELECT count(*) FROM artifacts WHERE id=?AND status='disabled'AND decay_horizon=21",(aid,)).fetchone()[0]==1
        assert source.execute('SELECT count(*) FROM bench_history').fetchone()[0]==0
        with sqlite3.connect(store/'strategy_store_snapshot.db')as target:source.backup(target)
    dedup=read(out/'deduplication.json');inputs=read(out/'input_verification.json')
    save(HERE/'independent_verification.json',dict(status='verified_native_CS_spread_predictive_rejection',native_diagnostics=audited,actual_factor_analysis_calls=3,price_label_cells_checked=label_cells,label_session_min=min(days),label_session_max=max(days),peer_comparisons=len(dedup['compared']),peer_skips=len(dedup['skipped']),new_Registry_definitions=1,disabled_sdm_factors=1,actual_account_attempts=0,actual_bench_rows=0,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    save(HERE/'process_receipts.json',dict(source_freeze=dict(session_id=98323,actual_exit_code=0),initial_tests=dict(session_id=98731,actual_exit_code=0,passed=24),final_input_factor_tests=dict(session_id=7877,actual_exit_code=0,passed=26),registration_regression_tests=dict(session_id=42734,actual_exit_code=0,passed=34),initial_prepare=dict(session_id=64384,actual_exit_code=1,factor_analysis_calls=0),resume_analysis=dict(session_id=48678,actual_exit_code=0,factor_analysis_calls=3),initial_and_final_input_test_counts_not_additive=True,feature_and_registration_reruns=0))
    owner=HERE/'owner_sources';owner.mkdir()
    for name in ['agent/backtest/loaders/corwin_schultz_spread.py','agent/backtest/loaders/corwin_schultz_spread.md','agent/src/factors/zoo/core/cs_highlow_spread_month.py','agent/src/tools/sdm_register_tool.py','agent/tests/test_sdm_register_decay_horizon.py','agent/tests/test_corwin_schultz_spread.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']:
        dst=owner/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
    rows=['# Corwin–Schultz月度价差：原生预测检验拒绝','',
        '新增1个研究数学定义，完成原生输入、Registry计算和3次真实factor_analysis，覆盖42个月及前后各21个月。输入覆盖与去重通过，但冻结来源方向的预测稳定性失败。新增实际策略账户／bench均为0，隔离SDM因子已disabled；不是新增有效alpha。','',
        '| 检验 | IC均值 | IR | IC为正比例 | 期数 |','|---|---:|---:|---:|---:|']
    for split,label in [('all','全窗口'),('first_half','前半'),('second_half','后半')]:
        s=result['summaries'][split];rows.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} | {s['ic_count']} |")
    rows += ['',f"每期至少{result['minimum_stocks_per_date']}只配对有效股票。全窗口及前半不达标，后半虽均值为正也不通过IR门槛；不截取后半、反转符号、改变窗口／权重／成本挽救。原34.40%年化／19.98%回撤实际账户不变，50%／25%总目标未完成，非独立样本外。",'',
        '## 来源与本地原生扩展','',
        '完整阅读冻结OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5的BidAskSpread.py及Corwin–Schultz SAS估计核心与月度聚合。2次源码GET均200、Git blob SHA逐个匹配；缓存tree、SignalDoc、GPL2复用。源码仅归档阅读，未执行或导入。原1986论文使用Fitch报价，来源自己以高低价估计替代且标为2_fair；原始论文未全文读取，不称完整复现。','',
        '新本地原生loader先以先前收盘价作加法隔夜跳空调整，再计算两日beta/gamma/alpha，逐日max(spread,0)后按月平均，保留来源至少12个有限估计的门槛。不是先平均再置零；不是EDGE估计器，也不将估计价差替换实际佣金／滑点。Sign=+1来自来源定义，不是将旧负EDGE失败改方向。','',
        '严格公共数据适配不推断CRSP买卖均价标志，不保留旧高低价补坏日；零量、坏区间和缺失对保持未知。要求完整XNYS源月，源月及前一交易日已知非普通事件整月排除。使用既有名义高低收盘价与名义股数成交量，无新行情、财务、分红或公司行动采集。当前文件哈希不认证历史首次可得或事件全集。','',
        f"独立标量重算{inputs['scalar_valid_pairs']}个有效两日估计，{inputs['unknown_pairs']}个未知；最大绝对差{inputs['maximum_pair_abs_error']:.3g}。另核对{inputs['scalar_valid_months']}个有效月度估计和{inputs['unknown_months']}个未知。真实未来OHLC／成交量扰动及历史截断前缀完全一致。{len(dedup['compared'])}个可比缓存peer未达到平均绝对Pearson>0.99重复门槛；{len(dedup['skipped'])}个覆盖不足跳过，未声称穷尽全Registry。",'',
        f"标签仅复用上一轮已纠正的不含现金分红价格标签。本轮再独立核对全部{label_cells}个有效标签与名义收盘价端点，实际19–23交易日，非固定21行。SciPy逐期重算全部三组IC并核对原生分组诊断文件。分组曲线没有完整账户费用和资金会计，不是扣费策略收益。",'',
        '## 原生注册接口缺口与恢复','',
        '初次准备完成输入／Registry／去重后，sdm_register接收decay_horizon=21却仍保存默认20，断言在任何factor_analysis之前中止（实际exit1）。不是仅调用漏参：原生工具schema和execute均不支持该字段，kwargs被静默忽略。已扩展该原生接口，显式整数0–512验证并写入Artifact，省略仍默认20；11项新真实SQLite／无效输入检查及23项既有注册／治理检查共34项通过。','',
        '从终止检查点恢复，使用原生store API修正同一个created记录为21，保存前后回执；没有重新生成输入、Registry得分或重新注册。随后3次真实factor_analysis完成并禁用该因子，SQLite稳定快照1个disabled、0条bench。原错误日志、原工具源码、冻结清单及恢复计划均保留。该字段是描述性衰减元数据，不自动改变实际标签、持有周期或换仓频率。','',
        '最终输入／因子相关26项检查通过（135条既有时区警告），包括负值逐日截断、隔夜调整、最低观测、事件掩码、坏日不补齐、完整日历、前缀与未来扰动、全core回归。初稿24项和最终26项不能相加。全core现在102个数学定义，其中93个research，不等于102个有效股票alpha。','',
        '证据：protocol.json、implementation_freeze.json、pre_analysis_interface_correction.json、runtime/factor_receipts.json、screen_results.json、independent_verification.json、process_receipts.json及evidence_manifest.json。完成目录不可覆盖重跑。未下单、部署、推送或变更运行服务。','',
        '来源：[冻结高低价估计源码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/PrepScripts/corwin_schultz_edit.sas)。']
    (HERE/'README.md').write_text('\n'.join(rows)+'\n')
    files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='evidence_manifest.json'and x.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,new_factor_analysis_calls=3,new_account_attempts=0,new_actual_benches=0,goal_complete=False))
    print('SEALED_CS_SPREAD_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
