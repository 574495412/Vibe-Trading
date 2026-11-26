"""Seal source-admitted Markov gates, matched controls and economic rejection."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,platform,sqlite3
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');prep=read(HERE/'prepared.json')
    r=read(HERE/'native_results.json');a=read(HERE/'independent_verification.json');m=read(HERE/'independent_model_verification.json')
    for group in ['owner_hashes','input_hashes']:
        for name,digest in f[group].items():assert sha(name)==digest,name
    for name,digest in read(HERE/'account_implementation_freeze.json')['hashes'].items():assert sha(name)==digest,name
    assert r['actual_completed_accounts']==a['actual_completed_accounts']==r['actual_initial_benches']==a['actual_initial_benches']==8
    assert m['all877_admitted'] and m['known_model_endpoints_checked']==877 and m['actual_additional_validation_refits']==6
    assert '51 passed'in(HERE/'tests_final.log').read_text()
    dbpath=HERE/'runtime/strategy_store.db';backup=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as db,sqlite3.connect(backup)as snap:
        assert db.execute('select count(*)from bench_history').fetchone()[0]==8
        assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==8
        db.backup(snap)
    save(HERE/'actual_store_readback.json',dict(snapshot_path=str(backup),snapshot_sha256=sha(backup),actual_initial_benches=8,disabled_artifacts=8,logical_snapshot_after_terminal_native_runs=True))
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for name,digest in original['original14financial_files_exact'].items():assert sha(name)==digest,name
    save(HERE/'original_baseline_readback.json',original)
    bykey={x['key']:x for x in a['accounts']}
    assert not any(x['calendar_cagr']>=.5 and x['max_drawdown']>=-.25 for x in a['accounts'])
    prior=Path(p['numerical_resume_from']['previous_study']);old=read(prior/'native_model_records.json')
    current=read(HERE/'native_model_records.json');oldknown={x['execution']:x for x in old if x['known']}
    for x in current:
        if x['execution']in oldknown:
            before=oldknown[x['execution']]
            for k in ['parameters','filtered_last','smoothed_last','risk_on','log_likelihood']:
                assert x[k]==before[k],(x['execution'],k)
    save(HERE/'model_cache_readback.json',dict(reused876_native_fit_fields_exact=True,new_native_gap_fit=1,
        primary_unique_daily_model_endpoints=877,old_v1_actual_preflight_fits=2,old_v2_primary_fit_calls=877,
        old_v2_additional_boundary_diagnostic_fit=1,current_gap_recomputation_calls=1,current_future_prefix_validation_refits=6,
        no_new_hyperparameter_search=True,no_return_labels_used_in_fit=True))
    status=dict(status='native_Markov_gate_accounts_complete_economically_rejected',actual_new_native_accounts=8,
        complete_accounts=8,actual_initial_benches=8,disabled_artifacts=8,primary_model_endpoints=877,
        reused_primary_endpoints=876,new_gap_recomputation=1,validation_refits=6,native_tests_passed=51,
        new_factor_analysis_calls=0,new_Registry_definitions=0,new_accepted_stock_alphas=0,
        original14financial_files_exact=True,NAV_rows_checked=a['NAV_rows_checked'],fills_checked=a['fills_checked'],
        target_cells_checked=a['target_cells_checked'],goal_complete=False,independent_OOS=False,
        historical_source_firstseen_certified=False,production_eligible=False,orders=0,services_changed=False)
    save(HERE/'final_status.json',status)
    lines=['# Markov波动状态与股票组合：8个原生账户，门控经济拒绝','',
        '两状态模型输入及数值验证通过，但门控大幅降低实际净收益，标准及双倍成本均未达到年化≥50%/最大回撤≤25%。8个新账户全部覆盖877个评价交易日，并有8条实际SQLite初始bench；包含同日历/预算对照，不是8个独立策略。所有研究记录disabled，保留失败，不调整状态、模型或仓位救回。','',
        '| 规则 | 标准净年化 | 最大回撤 | 双倍成本净年化 | 最大回撤 |','|---|---:|---:|---:|---:|',
        '| 原42月基准（复用） | 34.40% | 19.98% | 32.88% | 20.33% |']
    labels=[('calendar_adaptive','同日历/原预算对照'),('gate_adaptive','Markov门控/原预算'),('calendar_full','同日历/满仓对照'),('gate_full','Markov门控/满仓')]
    for key,label in labels:
        x,y=bykey[key+'_standard'],bykey[key+'_stress']
        lines.append(f"| {label} | {x['calendar_cagr']:.2%} | {-x['max_drawdown']:.2%} | {y['calendar_cagr']:.2%} | {-y['max_drawdown']:.2%} |")
    lines+=['',
        '满仓对照40.38%是对照收益，不是门控带来的收益，也未满足50%目标。原预算门控5.73%远低于匹配34.85%，满仓门控5.06%远低于匹配40.38%；压力下两条门控还超过25%回撤。不能因模型数值稳定或对照较强而宣称宏观状态创造增量alpha。','',
        '## 来源与原生实现','',
        '参考为[QuantConnect官方文档最终完整例子](https://www.quantconnect.com/docs/v2/research-environment/applying-research/hidden-markov-models)，按实际抓取HTML及最终算法文本SHA固定。原算法是statsmodels MarkovRegression，并非hmmlearn；实际输入是日收益，不是注释所说的标准差。早期研究图的整段平滑标签和datetime.now历史上界没有用于历史交易状态。GitHub完整树已抓取，但commit API403后未重试，不称已验证commit；源文档字节版本及后端实现另行固定。','',
        '采用756个已完成SPY调整价收盘/755个简单收益、2个状态、各自均值及方差、原BFGS/EM初值、无随机重启或搜索。后端固定statsmodels0.14.6；数值迭代上限在真实模型前冻结为1000，相比后端默认100是一项明确的本地数值适配。源state0=低方差假定被逐次实测验证，不按历史账户收益重排标签。','',
        '本地原生quantlib.markov_regime负责模型，backtest.loaders.markov_regime_inputs负责价格身份、完整XNYS网格和执行前缀。每个执行日只使用立即前一会话的收盘及此前756点，建模可用时钟为完成收盘+1h，早于执行开盘。只取该过去窗口最后一个平滑后验，并验证其等于最后过滤后验；不能用窗口内较早平滑状态回填旧交易日。','',
        '信号SPY仅复用已有原始Yahoo缓存，通过既有原生调整价解析器；未来日期在验证前裁掉，显式调整值缺失不回退原始价。没有新增行情请求，也没有新增执行或选股证券。调整价是信号输入，股票资金账户继续排除全部现金分红；当前缓存/模型时钟不认证历史API首次出现或源规则在2023起点前已公开。','',
        '## 状态、时钟与冻结账户','',
        f"877个执行日状态全部可用，其中风险开启{prep['risk_on_opens']}日、关闭{prep['risk_off_opens']}日，状态翻转{prep['model_flips']}次。原42个月度执行加翻转后共{len(prep['expanded_executions'])}个执行日历。每个预算方案都有相同日历对照，非月度只按实际已成交持仓的开盘名义比例调整；空仓重入才采用最近已知月度排名，不额外选新因子或重新训练股票评分。",'',
        '实际通过hypothesis→配置→Scaffold→受支持SignalEngine funded-state选择器→backtest→Link→SQLite初始bench。执行与NAV由原生引擎负责，辅助脚本只准备输入、核对和报告，不存在主用的外部资金模拟器。共同市场状态不复制成数百个股票IC；本轮0新Registry定义/0新factor_analysis。现有core库存106不因这次模型多出877个alpha。','',
        '账户为原2023-04-03–2026-09-30、USD10000、固定2022美国495股及8个执行继承代码、无杠杆整数股、原生结算、全部现金分红排除；月度Top10/drop1与原0.5–1预算保留，并明确列出1.0预算对照。标准单边佣金为成交额0.3%/最低USD1，滑点0.1%，压力均翻倍。日历年化采用365.25/实际日期跨度，native bench的252bar年化独立保留。','',
        '源账户SPY/TLT、盘中、百万美元和其费用/券商设置没有移植；本地是股票/现金门控适配，不称源资产组合或源收益复现。结算资金不会为了重入而提前解锁，少成交或等待下次计划日期属于本账户实际结果，不把目标仓位当已成交仓位。','',
        '## 数值预检和完整历史保留','',
        'V1有875个单日调用在MLE前遇日历尾部越界，仅最后两天真实拟合，0资金账户。V2修复为仅验证执行前缀，完成877次真实MLE；876通过，一天原始后验出现1.0000000000000002，精确逐分量<=1检查拒绝，因此仍0账户。另一次同参数诊断及独立Hamilton递推证明该差异恰为一个double机器精度，且源argmax状态一致。两批均已单独封存，旧UNKNOWN没有改写。','',
        'V3仅统一逐分量边界与原有sum/末端一致性1e-10容差，并记录原始范围残差；不裁剪后验，不改argmax、似然模型、优化器、参数、数据或金融规则。精确代码差异及876个缓存模型的参数/后验/状态/LLF逐字段一致已核对；通过原生接口重算缺口1条。实际账户前另固定SDM文案名称，避免把继承termgate文字误作Markov来源。','',
        '51项相关检查通过，包括真实合成MLE、边界异常、源身份/缺失调整、完整日历、未来坏值/尾部和funded-state选择器。保留V2新增测试的频率属性差异及准备器测试门槛拒绝；随后只修正测试对频率元数据的比较，日期和数值继续精确相等。','',
        f"独立Hamilton递推核对877个端点、{m['independent_Hamilton_return_observations']}个重叠窗口内收益计算，最大后验误差{m['max_posterior_error']:.3g}、LLF误差{m['max_log_likelihood_error']:.3g}；不是662135个独立交易日。首/中/末三个实际模型各做未来扰动和截断重算，共6次真实验证拟合，参数、后验和状态精确相同。V1两条有效模型也与完成批相同。",'',
        f"全部实际账户独立复核{a['NAV_rows_checked']}行NAV、{a['fills_checked']}笔成交、{a['target_cells_checked']}个目标单元。最大NAV误差{max(x['max_nav_error']for x in a['accounts']):.3g}USD，现金误差{max(x['max_cash_error']for x in a['accounts']):.3g}USD；实际持仓、源状态、费用、滑点和结算逐项匹配。原基准14个财务文件当前哈希精确一致，保存8条实际bench的逻辑SQLite快照，不认证原可变SQLite的历史字节保管。",'',
        '研究窗口已反复观察，滚动因果计算不等于独立样本外。没有订单、部署、运行服务变更、提交或推送；50%/25%总体目标仍未完成。In & Out的11资产来源/数据准入未知另行保留，不混入本批账户收益或6个历史账户UNKNOWN计数。','',
        '证据：[冻结协议](protocol.json)、[模型/输入冻结](implementation_freeze.json)、[账户阶段冻结](account_implementation_freeze.json)、[原生模型](native_model_records.json)、[独立模型核对](independent_model_verification.json)、[实际账户结果](native_results.json)、[独立账户核对](independent_verification.json)、[缓存读回](model_cache_readback.json)、[SQLite读回](actual_store_readback.json)、[最终状态](final_status.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    import statsmodels,numpy,pandas,scipy
    save(HERE/'runtime_environment.json',dict(python=platform.python_version(),platform=platform.platform(),statsmodels=statsmodels.__version__,numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__))
    print('MARKOV_NATIVE_COHORT_READY_TO_SEAL',a['actual_initial_benches'],a['NAV_rows_checked'],flush=True)
if __name__=='__main__':main()
