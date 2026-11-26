"""Close actual native Kelly finite-branch outcomes and preserved startup guard."""
from common import HERE,read,save,sha


def main():
    assert not(HERE/'README.md').exists()
    r=read(HERE/'results.json');traces=r['funded_trace_checks']
    weights=[item for trace in traces for item in trace['source_weight_checks']]
    prefixes=[item for trace in traces for item in trace['causal_checks']]
    diagnostic=dict(actual_funded_trace_calls=sum(t['funded_trace_calls']for t in traces),actual_source_weight_checks=len(weights),actual_causal_state_checks=len(prefixes),max_weight_error=max(w['max_source_weight_error']for w in weights),max_KKT_relative_error=max(w['kkt_relative_error']for w in weights),mean_positive_target_assets=sum(w['positive_target_assets']for w in weights)/len(weights),minimum_positive_target_assets=min(w['positive_target_assets']for w in weights),maximum_positive_target_assets=max(w['positive_target_assets']for w in weights),history_rows_min=min(w['observations']for w in weights),history_rows_max=max(w['observations']for w in weights),scope='Observed target trajectories,not causal loss attribution or future-profit estimates')
    save(HERE/'outcome_diagnostics.json',diagnostic)
    storage=read(HERE/'runtime/accounts_v2/storage_deduplication.json')
    lines=['# Kelly只做多对数矩近似：原生资金研究','','保留固定2022美国495股＋8执行继受证券、USD10,000、2023-04-03至2026-09-30，',
        '含3月31日bootstrap的完整877行NAV、42次月度决策。原Top10/drop1和预算0.5–1、',
        '无杠杆整数股、原现金结算及全部现金分红排除合同不变。只改变入选股票的权重配置。','',
        '| 原生账户 | 费用 | 扣费日历年化 | 最大回撤 |','|---|---|---:|---:|']
    for a in r['accounts']:
        name='原组合等权'if a['policy']=='baseline'else'Kelly只做多近似';cost='标准'if a['cost']=='standard'else'双倍'
        lines.append(f"| {name} | {cost} | {a['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} |")
    lines+=['','达到50%年化／25%最大回撤的历史候选：'+('有，仍需独立验证。'if r['target_historical_candidate_found']else'无。'),
        '保留失败，不缩短估计历史、选择收益较好子区间、修改q、正则、fraction、预算或费用救回结果。','',
        '## 来源与必须区分的公式','',
        '[universal-portfolios Kelly源码](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/kelly.py)',
        '固定提交00af0d4ce30c184a212203c3dcb2cb76a820f925、声明版本0.4.17。新增归档HTTP200一次，',
        '五份支持源码／版本／许可按哈希复用，10次原生DocReader读取Kelly全文、实际opt_markowitz、',
        'rolling_cov_pairwise、Algo默认／权重／held_b／价格转换、README、版本及完整FMIT许可。',
        '原始Kelly文献全文未读。源码只读参考，本地按数学模型独立实现，未复制、导入或执行下载代码，',
        '未运行其财富模拟器或发送反馈消息。FMIT是Feedback MIT，不冒称普通MIT。','',
        '来源名称为Kelly，但实现使用每日对数收益均值μ与样本协方差Σ的二次近似，',
        '不是直接最大化历史样本的log(1+组合收益)。只测来源支持的long_only=True分支，',
        '其余固定为window=inf、min_history=50、r=0、q=1、reg=0、fraction=1、gamma=0、mu_estimate=False。',
        '默认long_only=False的无约束多空分支不符合本现金合同，没有执行或归一化冒充无杠杆改进。','',
        '实际opt_markowitz把名为max_leverage的1作为QP等式A·w=1，而不是≤1。',
        '原生忠实于该有限输入分支：min wᵀΣw−μᵀw，w≥0、sum(w)=1；',
        '因P=2Σ，不能少掉风险项的系数。所有预期均值为负也仍完全分配来源的单位股票预算，',
        '不会自行改成现金。最后乘原账户预算0.5–1，不使用来源无约束杠杆解。','',
        '## 原生输入、求解和适配边界','',
        'portfolio新增expanding_log_moments和long_only_log_growth，输入由原生expanding_log_history拥有。',
        '窗口是从既有2020价格缓存起至已完成决策日的全部可用历史，不是认证的全市场完整历史。',
        '只取相邻已知正价格的每日log比；缺失及已知非普通事件日保持NaN。',
        '来源_convert_prices使用前向填充的前价并设置初始零收益，本地不采用这两项，',
        '所以这是明确的观察值输入适配，不称来源完整预处理或CRSP全收益复现。',
        '沿用纯拆股、排除现金分红的风险价格代理，缓存版本不认证历史首次可得。','',
        '均值按各股票已观察日志计算，协方差按共同已知日的ddof1样本值；不年度化。',
        '每个选中股票和每对股票至少50个真实观察，方差至少1e−8，所有选中矩阵元素有限。',
        '来源删除缺失均值／低方差股票、把缺失协方差置0的分支未采用；本地不删所选股票或修补缺失。',
        '原生当前只支持正定矩阵；来源可支持部分半正定输入。非正定仍UNKNOWN，不加岭或PSD修补。',
        'Cholesky后的非负最小二乘／乘子求根加活动面等式精化，要求单位质量、非负和相对KKT≤1e−9。',
        '它求解同一凸目标，不声称与CVXOPT有限容差结果逐位相同；没有外置资金模拟器。','',
        'gamma=0意味着来源本次权重公式不使用last_b；实际持仓仍决定原Top10/drop1成员，',
        '实际整数股、现金可买性及结算继续反馈至后续选择，未强制使用原组合未来持仓。',
        '月度选择、动态成员和原账户预算属于本地适配，不是来源固定池日频组合。','',
        '## 实际运行与完整核验','',
        f"正式账户尝试{r['native_attempts']}个、完整成功{r['actual_successful_native_accounts']}个、真实SQLite initial bench {r['actual_initial_bench_rows']}条、UNKNOWN {len(r['unknown_accounts'])}个，包含两个对照。",
        '实际hypothesis→config→SignalEngine→backtest→link、成功状态、原生工件及bench均核对，',
        '隔离研究记录全disabled。项目0.1.18原生现金账户是主收益来源；新增模块为本地扩展，',
        '不冒称上游官方盈利策略。新Registry定义及factor_analysis均0，因为这是配置方法。',
        '两对照的14份金融文件与原34.40%／19.98%、压力32.88%／20.33%逐字节一致；原基准哈希另核对。',
        '旧配置函数AST不变，先前EG、PAMR和OLMAR失败记录均保留。','',
        '80项相关测试通过。12组独立全部非空支持面枚举对照最大权重误差2.22e−16；',
        '三个实际历史截点的独立log数据／矩阵／权重和未来扰动／截断通过。',
        f"{diagnostic['actual_funded_trace_calls']}次实际选择轨迹核对开盘、持仓、可用现金及开盘权益，",
        f"{len(weights)}组资金权重独立对照最大误差{diagnostic['max_weight_error']:.3g}；{len(prefixes)}次真实资金状态未来扰动／截断一致。",
        f"实际最大相对KKT误差{diagnostic['max_KKT_relative_error']:.3g}，目标正权重平均{diagnostic['mean_positive_target_assets']:.3f}只、范围{diagnostic['minimum_positive_target_assets']}–{diagnostic['maximum_positive_target_assets']}。",
        '这些描述目标而非实际成交持股数，也不是收益因果归因。','',
        '第一次启动在隔离路径预检处发现脚本替换把STRATEGY变量名损坏，尚未进入任何场景创建。',
        '旧run_native.py、日志与空accounts_v1目录保留，正式场景／bench均为0。',
        '只修复配置键和实际批次路由，新run_native_v2/evaluate_v2与修复收据在正式账户前按哈希固定；',
        '金融模块、信号、输入和费用保持原冻结版本。accounts_v2的四个完整账户不回写旧失败。',
        f"为控制磁盘占用，用同输入的已完成原生对照作报价缓存种子，{len(storage['links'])}份行情工件仅在完整SHA相等后共享；",
        '不删除旧证据、不改变实际行情字节或资本合同。资源准入收据单独保留。','',
        '标准佣金0.003是成交金额30bp、最低USD1，滑点10bp；压力三项全部翻倍。',
        '日历年化按完整原生NAV时间跨度／365.25计算，bench的252交易日annual_return另留。',
        '本窗口已反复观察，不是独立样本外或交易资格。没有新增行情、SEC财务、分红、公司行动采集，',
        '没有订单、部署、推送或服务变更。50%／25%总目标仍未完成，宏观新闻历史缺口继续保留。','',
        '证据：[协议](protocol.json)、[结果](results.json)、[实际bench](final_bench_readback.json)、',
        '[测试](test_receipt.json)、[预检](preflight_results.json)、[真实配置核验](outcome_diagnostics.json)、',
        '[启动修复](implementation_integration_fix_v2.json)、[存储准入](storage_seed_admission.json)。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    save(HERE/'report_receipt.json',dict(README_sha256=sha(HERE/'README.md'),outcomes_from_actual_native_accounts=True,financial_rules_retuned=False))
    print('REPORTED_KELLY',r['actual_successful_native_accounts'],len(weights),flush=True)


if __name__=='__main__':main()
