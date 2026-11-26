"""Report native evidence and unknown returns without changing frozen rules."""
from common import HERE,read,save


def main():
    r=read(HERE/'results.json');p=read(HERE/'protocol.json');model=read(HERE/'runtime/model/verification.json')
    labels={'full':'原固定三因子','learned':'因果 Ridge 学习权重','benchmark':'独立 SPY'}
    lines=['# 原三因子的因果 Ridge 组合研究','',
        '学习权重未通过冻结门槛。2023-01-03 至 2026-09-30，标准成本年化从原组合的 27.55% 降至 22.58%，最大回撤从 27.26% 降至 22.60%；压力成本为 20.94%／22.19%。仍是收益与回撤取舍，未同时提高收益和降低回撤。前期学习模型预测方向失效，两个前期学习账户因实际持有 TWTR 而中止，完整收益为 UNKNOWN。', '',
        '| 窗口 | 策略 | 成本 | 完整日历年化 | 最大回撤 | 实际 bench |','|---|---|---|---:|---:|---:|']
    for cohort in ['early','later']:
        for policy in ['full','learned','benchmark']:
            candidates=[a for a in r['accounts'] if a['cohort']==cohort and a['policy']==policy] if policy!='benchmark' else r['benchmarks'][cohort]
            for cost in ['standard','stress']:
                found=[a for a in candidates if a['cost']==cost]
                if found:
                    a=found[0];values=f"{a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | 1"
                else:values='UNKNOWN | UNKNOWN | 0'
                lines.append(f"| {'2021–2022' if cohort=='early' else '2023–2026.09'} | {labels[policy]} | {'标准' if cost=='standard' else '压力'} | {values} |")
    lines+=['','SPY 表内记录沿用同合同已经封存的独立原生账户，不计入本轮新增 bench。每个窗口独立起资，不能拼接这两个账户成年化连续业绩。','',
        '![完成账户的原生净值和回撤](native_results.png)','',
        '原生实际尝试 8 次，其中成功 6 个账户／6 条 initial bench，失败 2 次／0 bench。四个原组合复跑成功且与封存基线自身 NAV、收益和回撤精确一致；成交、交易、持仓、目标、资金、行动 6 类文件逐字节一致。所有成功账户完成后立即独立核对逐日现金、股数、费用、目标与 NAV，再读回运行状态与实际 SQLite bench。失败路径不画收益曲线、不赋予期末收益、不称作成功回测。', '',
        '## 固定学习规则','',
        '沿用原始 2020 年 12 月固定 505 股和三项 Registry 因子 M（252–21 日动量）、A（加速度）、F（原申报窗口反应）。没有增加新的经济因子、行业、数据下载、选股数、换仓次数或预算。每个决策时点使用三个原始因子的截面百分位减 0.5，F 未知时仅在模型矩阵填中心值 0，并单列 filing_missing 指示变量；原始 F 数据继续保持未知。缺失指示变量是模型设计特征，不应包装成独立经济 alpha。', '',
        '模型为 Ridge、alpha=0.05、不拟合截距，按月用最近 24 个已结束月份重新拟合，至少 12 个成熟月份才启用。标签为既有次月收盘收益的截面秩减 0.5，每个可观察股票月等权。训练观测日严格早于当前决策，标签结束日不晚于当前已完成收盘；下一实际交易日开盘执行。系数允许由过去数据学习为负，没有在看完本轮结果后手动反转因子或调权。', '',
        '权重经项目支持的 `combine_factors(method="explicit", standardize=False)` 进入原生组合，再用 SignalEngine、hypothesis/config、backtest、link 和 bench 链形成账户。L1 权重归一化只缩放同日预测，不改变其排序。前 12 个决策沿用原固定组合；首次学习决策为 2021-12-31。69 个月中 57 个月实际拟合，其中前期 12 个、后期 45 个，不能声称前期 24 个月都在测试已训练模型。', '',
        '参考并固定 [Qlib Ridge 配置]('+p['references'][1]+') 和 [线性模型实现]('+p['references'][0]+')，MIT 源码只作核对，模型使用本环境 scikit-learn 1.9.1。Qlib 配置是 CSI300/Alpha158、不同预处理、分段及交易合同；这里只复用其线性 Ridge 基准思想和固定系数，不是 Qlib 原流程或原收益复现。月度滚动、现有三个因子和缺失指示变量属于本地研究。', '',
        '## 预测与训练时钟','',
        '| 窗口 | 评分 | 原生平均 IC | IR | 正 IC 比例 | 样本月数 |','|---|---|---:|---:|---:|---:|']
    for x in r['predictive']:
        lines.append(f"| {x['cohort']}/{x['split']} | {x['policy']} | {x['ic']:.6f} | {x['ir']:.4f} | {x['positive_ratio']:.2%} | {x['months']} |")
    lines+=['',
        '主诊断 16 次 factor_analysis，另对前期全部 12 个真正学习月份补 2 次诊断，共 18 次；逐期 Spearman 独立复算通过。补充诊断不替换原 all 窗口门槛。后期学习 IC 0.042453 虽超过 0.03，IR 0.3378 仍低于 0.5；前期真正学习月份 IC −0.075899，方向失效。原门槛 IC >0.03、IR >0.5、正 IC 比例 >55% 不变，不用更好的后半段替代跨窗口验证。', '',
        f"57 次拟合的独立正规方程系数最大误差 {model['maximum_independent_coefficient_error']:.3g}。把尚未结束标签的方向及未来特征全部扰动，过去评分与权重精确不变；截断未来历史得到同一过去结果。4 项对抗测试覆盖成熟标签隔离、未结束标签、未来特征、暖机回退、缺失 F 保留及无效标签时钟拒绝。原始测试暴露了 native 组合丢失规则日期频率元数据的问题；只恢复调用者轴元数据，69 个月权重和预测逐项不变，修复与原冻结字节均保存在 [工程澄清](implementation_amendment.json)，金融规则未改。", '',
        '[权重轨迹审查](model_weight_review.json) 单列缺失指示变量：其中位绝对归一化权重约 6.74%，并记录了实际已成交持仓的 F 覆盖，不把模型改进全部归因于经济因子。每次训练的起止月、最晚标签结束日、样本数与系数均有记录。', '',
        '## 实际持仓 TWTR 与数据优先级','',
        '前期标准和压力账户均在 2022-10-28 因实际持有 TWTR 触发原生 UNRESOLVED_MATERIAL_ACTION。已有 [SEC 8-K](https://www.sec.gov/Archives/edgar/data/1418091/000119312522272772/d411753d8k.htm) 能证明 2022-10-27 完成及每股 USD54.20，但受理加一小时的可用性为 2022-10-29T01:22:36Z，晚于 10-28 美股开盘。原生 known_cash_merger 预检明确拒绝，不能把法律完成日当作开盘前已知，也不能把该持仓当零损失、伪造卖出或猜测付款。', '',
        '本轮只核查这一实际持仓，未改任何金融输入或现金引擎。后期两个已完成账户的年化已经低于原组合，足以否定要求各成本／窗口全部改善的联合门槛；前期因子门槛亦失败。因此停止进一步为该候选补公司行动时钟，保留前期 UNKNOWN，而不是扩展低优先级数据工程。[持仓事件核查](held_event_review.json)。', '',
        '账户统一 USD10,000、整股、Top10、月末决策、下个真实 XNYS 开盘、每月最多主动替换 1 只、原生现金结算与期末处置。标准佣金30bp／最低USD1、滑点10bp，压力各项翻倍。现金分红在股票及 SPY 账户全部排除，必要非现金权利与终止本金保持原合同。本轮市场数据请求 0 次，源码获取 3 次。', '',
        '所有 14 个本批策略／因子克隆 disabled，假设 rejected。原 Registry 组件与之前封存的失败不变。已观察历史、条件发布商价格和名义单位、数据修订及股票池限制继续保留；时间规则成立不等于独立未来验证或市场级数据认证。港股旧研究保留，本轮美股学习结果不替代港股证据。没有订单、部署、交易服务变更、推送或新经纪模拟账户。', '',
        '证据：[冻结协议](protocol.json) · [原生账户及独立核验](results.json) · [主因子诊断](screen_summary.json) · [学习期补充诊断](supporting_model_factor_receipts.json) · [模型训练记录](runtime/model/training_records.json) · [来源](sources.json)。总体研究目标未完成。本轮排除这一固定 Ridge 方法，不进行事后正则系数、窗口、符号或持仓规则调优。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    save(HERE/'progress.json',dict(previous_turn='progress',previous_authoritative_evidence='Sealed8 native sector-residual accounts and16 predictive diagnostics',
        current_turn='progress',current_authoritative_evidence='Source-pinned causal learner,57 verified fits,18 native diagnostics,6 successful native accounts/benches plus2 retained failed attempts',
        data_followup='Stopped TWTR timing followup because completed later economic comparisons and early predictive gate already reject the frozen family',
        next_direction='Do not rescue this fitted-weight family. Revisit complementary factor mechanisms and Hong Kong learned combinations under their own frozen account contracts.',
        broader_goal_complete=False))
    print('REPORTED6 actual native benches,2 UNKNOWN failures,18 diagnostics,57 causal fits;goal incomplete')


if __name__=='__main__':main()
