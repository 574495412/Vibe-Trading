"""Seal the economic rejection and preserve source/engineering boundaries."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,sqlite3,subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    target=HERE/'evidence_manifest.json';assert not target.exists()
    r=read(HERE/'native_results.json');v=read(HERE/'independent_verification.json');s=read(HERE/'signal_prefix_verification.json');p=read(HERE/'prepared.json')
    assert r['attempts']==r['actual_completed_accounts']==r['actual_initial_benches']==10
    assert v['actual_completed_accounts']==v['actual_initial_benches']==v['isolated_disabled_artifacts']==10
    assert v['actual_NAV_rows_checked']==8770 and v['actual_fills_checked']==10474 and v['actual_target_cells_checked']==4411310
    assert s['actual_perturbed_recomputations']==s['actual_known_prefix_recomputations']==3 and s['past_signal_cells_compared']==830956
    assert p['native_cycle_states']==878 and p['actual_future_source_days']==341 and len(p['expanded_executions'])==209
    assert read(HERE/'test_receipt.json')['passed']==57 and '57 passed'in(HERE/'tests_final.log').read_text()
    frozen=read(HERE/'implementation_freeze.json');amendment=read(HERE/'implementation_correction_v2.json')
    assert amendment['native_accounts_rerun']==0 and not amendment['financial_rules_changed']and not amendment['protocol_changed']
    for path,h in amendment['corrected_owner_hashes'].items():
        assert frozen['owner_hashes'][path]==amendment['previous_owner_hashes'][path];frozen['owner_hashes'][path]=h
    for group in ['owner_hashes','input_hashes']:
        for path,h in frozen[group].items():assert sha(path)==h,path
    for link in read(HERE/'storage_links.json'):
        assert sha(link['path'])==sha(link['source'])==link['sha256']
        assert Path(link['path']).name.startswith('ohlcv_')
    cases={x['key']:x for x in v['accounts']}
    assert len(cases)==10 and all(not x['meets_50_25']for x in r['accounts'])
    for cost in ['standard','stress']:
        assert cases['cycle_blend_'+cost]['calendar_cagr']<cases['mean_budget_'+cost]['calendar_cagr']
        assert cases['cycle_only_'+cost]['calendar_cagr']<0
    con=sqlite3.connect((HERE/'runtime/strategy_store.db').as_uri()+'?mode=ro',uri=True)
    assert con.execute('SELECT count(*) FROM bench_history').fetchone()[0]==10
    assert con.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==10;con.close()
    table=['| 规则 | 标准成本年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    for policy,title in [('baseline','原月度自适应基准'),('calendar_control','扩展日历／原预算对照'),('mean_budget','扩展日历／75%预算对照'),('cycle_blend','50%常驻＋50%周期目标仓位'),('cycle_only','仅偶数周期目标仓位')]:
        a,b=cases[policy+'_standard'],cases[policy+'_stress']
        table.append(f"| {title} | {a['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {b['calendar_cagr']:.2%} | {abs(b['max_drawdown']):.2%} |")
    doc='''# FOMC 周期与原股票组合：原生账户拒绝

本批完成10次实际原生全窗口账户及10条实际SQLite初始bench，全部通过独立目标、成交、资金及净值核对。周期混合方案及仅周期方案均未达到50%年化／25%回撤，也未优于固定预算对照；保留失败，不改周数、方向、权重、窗口、股票池或成本来救回。

'''+ '\n'.join(table)+'''

财务合同不变：2023-04-03至2026-09-30、USD10000、原固定2022美国495股及8个执行继承代码、无杠杆整数股、原生资金结算、排除全部现金分红。单边佣金0.3%／最低USD1、滑点0.1%，压力情景全部翻倍。表中是365.25／实际日历跨度年化；原生bench另保存252bar指标。没有用5bp来源费用、ETF收益或较短窗口替代。

## 来源与本地适配

论文为Cieslak/Morse/Vissing-Jorgensen作者2018-02-12版本，原生DocReader分27个非截断片段覆盖53页；人工阅读方法和交易策略所在PDF页5–8，并视觉核对页5。没有声称阅读全文、重现作者1994–2016估计或原始市场超额收益。

GitHub为`returnandrisk/r-code@4c558f99d0353e9cdb84834aad8bfa9922559e26`，完整阅读PeterChan2015-03-14的Quantstrat文件。仓库metadata未识别license，但源文件头明确GPL3及以后；原参考代码保持原版权头，仅归档阅读，未执行、导入或复制到原生模块。独立实现数学日历与目标分配，原始同收盘成交的负移位hack没有照搬。

偶数周期周为0、2、4、6，分别为相对会议第二日的-1..3、9..13、19..23、29..33；工作日节假日仍计入，周末不计，已知下次会议在-6日重置，超出来源范围保持未知。来源是提前公布的2023、2024及2025–2026完整日历原文：35版本、33会议、30个窗口内实际声明日逐一一致。公告原时钟加1小时为处理假设；当前抓取及SHA不认证历史首次可得或未披露修订。

这不是原论文ETF／T-bill超额收益／每日收盘策略的完整复现。本地仍用原股票排名及实际持仓Top10/drop1；只在原42个月度执行日换股，在周期变化后的下一交易日开盘按已资助持仓实际开盘市值比例调整。空仓后的重新入场使用当时最近一个已知月度排名，无虚拟资金账户。原自适应预算A保持月内不变，混合目标为A×(0.5+0.5×even)，仅周期为A×even；它们是单个净额现金账户的目标公式，不是把两个假设净值相加。

扩展日历共有209个执行日，另设同日历A及0.75A对照。0.75A是固定预算对照，不宣称实际平均仓位完全相同。周期混合／75%对照标准实际平均多头仓位分别59.74%／63.51%，佣金分别USD2960.53／870.25；两者持仓、资金和价格路径不同，不能仅把费用相减归因。只有扩展日历的原预算对照在压力成本也弱于原月度基准，说明额外再平衡本身会产生实质影响。

## 原生所有权与验证

本地Vibe-Trading0.1.18、HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64加现有扩展。新增原生所有者`src/quantlib/fomc_cycle.py`及配套说明，组合通过受支持的`select_rebalance_targets_from_state`；会计、结算、费用和填单仍属于原引擎。这是本地研究扩展，不称上游官方已验证策略。公共宏观状态没有复制为503份独立横截面因子；新Registry定义和factor_analysis均为0，原股票得分保留，不新增有效因子。

57项相关检查通过，其中29项新增、28项既有。878个原生完整日历结果及878个可用来源前缀一致，341个有实际未来版本的日期再做真实扰动；共2097次原生周期调用。3个实际原生SignalEngine决策快照另做未来得分扰动及已知月度元数据前缀重算，830956个既有信号单元完全一致；不是所有状态、全部价格特征或历史首次可得的认证。

每个账户都实际经过hypothesis→GenerateConfig→Scaffold/SignalEngine→backtest→Link→实际SQLite bench读回，10个隔离克隆均disabled。两个原基准控制的7个主要财务文件逐字节匹配原账户。独立核对8770行实际NAV、10474笔实际成交、4411310个目标单元，并从实际成交／原行动流水还原持仓、费用、未结算现金及净值；最大NAV误差9.10e-12USD、现金误差7.28e-12USD。审计脚本是辅助对账，不产生用于筛选或决策的独立资金账户。

## 保留的工程中断与范围

原生账户开始前发现funded-state键应为`opens`，已修正helper及夹具并重验。首次基准成功后，报告器因NumPy布尔JSON写入而中断，恢复预检又遇到尚未生成的progress文件；错误日志、原脚本、原冻结清单和修正回执均保留。已从实际success、禁用状态和初始bench恢复唯一基准，不重跑、不重复计实验；其后9个账户完成。只修正报告序列化及恢复流程，源信号、财务规则和冻结协议均未改变。测试计数初稿30/27也保留，实际collect为29/28。

同SHA且字节完全相同的OHLC导出仅做存储硬链接，所有财务文件未替换。没有新行情、分红或公司行动采集，无下单、部署或服务变更。既有新闻语义覆盖继续是另一条未完成输入研究。本批只拒绝此固定股票篮子／下一开盘／原成本的周期适配，不能断言原论文其他市场、时段或执行口径无效。全部历史已观察，非独立样本外；50%／25%总目标仍未完成。

证据：`protocol.json`、`source_pin.json`、`source_schedule_admission.json`、`prepared.json`、`native_results.json`、`independent_verification.json`、`signal_prefix_verification.json`、`implementation_correction_v2.json`及`evidence_manifest.json`。
'''
    (HERE/'README.md').write_text(doc)
    save(HERE/'decision.json',dict(decision='REJECT_FROZEN_NATIVE_STOCK_CYCLE_ADAPTATIONS',new_accepted_factors=0,new_promoted_strategies=0,
        all_complete_accounts_fail_50_25=True,cycle_blend_underperforms_75pct_control_both_costs=True,cycle_only_negative_both_costs=True,
        original_baseline_unchanged=True,source_paper_etf_close_strategy_not_replicated=True,no_retuning=True,goal_complete=False))
    files=sorted(f for f in HERE.rglob('*')if f.is_file()and f!=target and '__pycache__'not in f.parts and not f.name.endswith(('-wal','-shm')))
    manifest=dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(f):sha(f)for f in files},effective_native_owner_hashes=frozen['owner_hashes'],input_hashes=frozen['input_hashes'],
        source_version=read(HERE/'source_pin.json'),actual_native_attempts=10,actual_complete_accounts=10,actual_initial_benches=10,
        relevant_checks_passed=57,new_unit_checks=29,existing_unit_checks=28,native_cycle_input_calls=2097,actual_future_source_dates=341,
        actual_NAV_rows_checked=8770,actual_fills_checked=10474,actual_target_cells_checked=4411310,signal_prefix_cells_checked=830956,
        baseline_control_financial_files_exact=True,primary_finance_engine='Vibe-Trading native GlobalEquityEngine/USCashAccount',
        new_registry_definitions=0,new_factor_analysis_calls=0,new_accepted_factors=0,new_promoted_strategies=0,
        decision='REJECT_FROZEN_NATIVE_STOCK_CYCLE_ADAPTATIONS',independent_OOS=False,goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    save(target,manifest)
    for f,h in manifest['files'].items():assert sha(f)==h,f
    print('SEALED_NATIVE_FOMC_CYCLE_REJECTION',len(files),sum(f.stat().st_size for f in files),sha(target),flush=True)

if __name__=='__main__':main()
