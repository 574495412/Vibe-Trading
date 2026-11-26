"""Seal the complete native cohort and inspect the actual group diagnostics."""
from pathlib import Path
import sqlite3
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    result = read(HERE / 'results.json')
    protocol = read(HERE / 'protocol.json')
    screen = read(HERE / 'screen_summary.json')
    rows = result['accounts']
    assert len(rows) == 16 and all(r['complete'] for r in rows)
    assert not any(r['historical_candidate'] for r in result['decisions'].values())
    batch = HERE / 'runtime/accounts_v1'
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        count = db.execute('select count(*) from bench_history').fetchone()[0]
        active = db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0]
        assert count == 16 and active == 0
    lifecycle = read(batch / 'evaluation_receipts.json')
    assert len(lifecycle['strategies']) == 16 and len(lifecycle['factors']) == 2
    groups = []
    for r in screen['results']:
        path = Path(r['factor_csv']).parent / 'artifacts' / r['factor'] / 'group_equity.csv'
        if path.exists():
            frame = pd.read_csv(path, index_col=0)
            final = frame.iloc[-1]
            groups.append({'factor': r['factor'], 'label_horizon': r['horizon'], 'split': r['split'],
                           'source': str(path), 'sha256': sha(path), 'final_group_values': final.to_dict(),
                           'monotonic_increasing': bool(final.is_monotonic_increasing),
                           'top_minus_bottom_diagnostic': float(final.iloc[-1] - final.iloc[0]),
                           'no_cost_label_diagnostic_not_account_profit': True})
    save(HERE / 'group_evaluation.json', groups)
    def table(horizon):
        names = {'momentum': '共同池动量对照', 'quality2': '动量＋毛利盈利能力', 'investment3': '再加低资产增长', 'benchmark': 'SPY 对照'}
        output = ['| 方案 | 标准净 CAGR | 标准最大回撤 | 双倍成本净 CAGR | 压力最大回撤 |', '|---|---:|---:|---:|---:|']
        for policy in protocol['markets']['US']['policies']:
            standard = next(r for r in rows if r['horizon'] == horizon and r['policy'] == policy and r['cost'] == 'standard')
            stress = next(r for r in rows if r['horizon'] == horizon and r['policy'] == policy and r['cost'] == 'stress')
            output.append(f"| {names[policy]} | {standard['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {stress['calendar_cagr']:.2%} | {-stress['max_drawdown']:.2%} |")
        return '\n'.join(output)
    audit = result['input_audit']
    text = f'''# 投资／质量多因子原生研究

**16 个原生账户完成并通过审计，四组多因子候选均淘汰。** 新年度输入合同、54 项预测诊断及分组评价均已完成，但没有确认更好的多因子策略。高收益／较好回撤总目标仍未完成；没有下单、部署、推送或新建经纪模拟账户。

## 账户合同

2023-04-03—2026-09-30，初始 USD 10,000，整股、结算现金、次日开盘、期末清仓。21／63 个实际交易日调仓各为独立可比组。Top 10、预算 100%，三个股票方案都在三因子共同可观察池排名；固定历史 495 股输入，因财报、类别和当前报价约束，每天实际共同池 {screen['data_quality']['eligible_min']}–{screen['data_quality']['eligible_max']} 股，中位数 {screen['data_quality']['eligible_median']:.0f}。不是当前全市场动态选股。

标准成本：佣金 30 bp、最低 $1、滑点 10 bp；压力成本全部加倍。费用、整股和可用现金会改变成交路径，不将压力收益简单视作同一毛收益减一笔费用。原生公司行动沿用冻结合同，未知现金权益零估值；WBA 已知并购资本锁定，或有权利零估值。税、现金利息、历史数据修订和支付认证边界沿用来源文档。

## 21 日调仓

{table(21)}

## 63 日调仓

{table(63)}

基本面组合降低了部分账户回撤，但收益损失很大，均落后同调仓周期的共同池动量与 SPY。没有因结果改变方向、窗口、持股数或权重。

共同池动量对照表现较强，但它只是在此次财务可观察池上的价格信号，不能包装成通过验证的新多因子策略。其股票池来自固定历史集合和严格数据覆盖条件，仍需识别覆盖选择效应、检验独立历史与来源可得性。此前更广股票池的动量账户和本池结果不能混用分母后直接排名。

## 原生因子与输入扩展

复用现有 Registry：`core_momentum_252_21`、`fund_gross_profitability`、`fund_asset_growth`。组合通过 native quantlib 的等权接口生成，再经受支持的 SignalEngine、hypothesis、配置、backtest、链接及 SQLite bench。没有把旧独立筛选账户注册成原生收益。

新增本地原生输入模块 `backtest.loaders.annual_filing_inputs`，从相同 SEC accession、USD、相邻年度字段准备资产增长和毛利率，按归档月度可得时钟展开；UNKNOWN 快照不会继续填旧值。毛利优先使用同申报收入减营业成本，直接毛利作为可认证输入路径，冲突保持未知。年度最大年龄 550 日、月度快照最大年龄 45 日，每日过期检查。首个加载日为 2023-03-31，评估起点为 2023-04-03。

输入独立复核：{audit['growth_values_checked']:,} 个资产增长、{audit['reported_gross_values_checked']:,} 个已有毛利率误差为零；新增 {audit['new_gross_values_from_same_filing']:,} 个同申报毛利快照，{audit['stricter_gross_unknowns']:,} 个冲突快照仍未知。62 项相关测试通过。原始来源是事后抓取的 companyfacts，不能由 accession 和散列推断完整的历史 API 版本认证。

## 预测与分组评价

54 次 native factor_analysis 使用 5／21／63 日非重叠标签，预测周期与调仓周期分别记录。21 日全窗 IC：动量约 0.0357，毛利盈利能力约 0.0013，低资产增长约 -0.0134；二／三因子约 0.0282／0.0178，稳定性均不足。

已检查实际 group_equity：21 日全窗毛利最高组累计指标约 1.318，最低组约 1.415；低资产增长最高组约 1.482，最低组约 1.664，均无正向单调性。两组合最高组虽高于最低组，中间组并非单调，且 Top 10 的真实成本账户仍显著较弱。这些数值是无成本标签分组诊断，不是可成交多空账户收益。[全部分组评价](group_evaluation.json) 保留各窗口、分段和文件散列。

## 来源与范围

GitHub OpenSourceAP 固定提交 `9f053398c4995651d822e90d81526d0644c6f3e5`，GPLv2 代码仅作定义参考，没有复制或执行。毛利论文来自 [Novy-Marx 的 NBER 工作论文](https://www.nber.org/papers/w15940)，实际通过原生 read_document 阅读第 1–14 页；资产增长来源及本地差异见[来源研究](source_study.md)。当前包 0.1.18，年度快照模块为本地扩展，不能称上游官方盈利策略。

本批没有新增可读 X 帖子、YouTube 视频或抖音字幕，上一批来源及访问限制继续保留。港股缺少同合同年度财报数据，未用美股数据代替；此前港股结果不变。

## 验收与限制

实际 SQLite bench：16 条。独立审计 {result['verification']['equity_rows']:,} 行净值、{result['verification']['fills']:,} 笔成交、{result['verification']['target_cells']:,} 个目标单元，最大净值／现金误差分别为 {result['verification']['maximum_nav_error']:.3g}／{result['verification']['maximum_cash_error']:.3g} 美元。每个成功账户后立即审计，全部结束后回读完整账户、源散列和 bench。

所有候选假设 rejected，全部 16 个策略与 2 个因子的本批研究记录 disabled，原有 Registry 组件源码及历史结论不被改写。所有收益为已观察历史，未取得新的独立样本外或经纪成交证据，不获得 paper/live 准入。本批和先前失败均计入搜索，不能按因子诊断或分组收益挑选最好片段。

[冻结协议](protocol.json)、[全部结果](results.json)、[预测诊断](screen_summary.json)、[来源清单](sources.json)、[验收摘要](verification.json)、[封存](completion.json)。原始来源、数据和逐账户回执保留在 ignored runtime。不要覆盖已有目录重跑；在隔离位置保留原始输入并依次执行 capture_sources.py、prepare.py、audit_inputs.py、run_native.py、verify.py、report.py，原生运行参数为 `--prepared inputs_v1 --batch accounts_v1`。来源散列变动应停止核对，不能覆盖冻结字节。
'''
    (HERE / 'README.md').write_text(text)
    files = [*HERE.glob('*.py'), *[HERE / n for n in ('protocol.json', 'sources.json', 'source_study.md', 'screen_summary.json', 'results.json', 'group_evaluation.json', 'verification.json', 'README.md')],
             ROOT / 'agent/backtest/loaders/annual_filing_inputs.py', ROOT / 'agent/tests/test_annual_filing_inputs.py', ROOT / 'agent/src/skills/factor-research/SKILL.md']
    save(HERE / 'completion.json', {'native_accounts': 16, 'actual_bench_rows': count, 'predictive_diagnostics': 54, 'tests_passed': 62,
         'all_research_artifacts_disabled': True, 'verification': result['verification'], 'input_audit': audit,
         'files': {str(p): sha(p) for p in files}, 'broader_goal_complete': False, 'orders_submitted': 0, 'services_changed': 0})
    print('SEALED', len(files), 'files;', count, 'native benches', flush=True)


if __name__ == '__main__':
    main()
