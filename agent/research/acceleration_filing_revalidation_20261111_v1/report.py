"""Present the revalidated historical reference without implying promotion."""
from pathlib import Path
import sqlite3
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    result = read(HERE / 'results.json')
    screen = read(HERE / 'screen_summary.json')
    source_audit = read(HERE / 'runtime/event_input_audit.json')
    batch = HERE / 'runtime/accounts_v1'
    assert result['historical_account_gate'] and not result['full_pool_predictive_gate']
    assert len(result['old_account_parity']) == 16 and all(p['accounting_columns_equal'] and p['core_fill_fields_exactly_equal'] for p in result['old_account_parity'])
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        benches = db.execute('select count(*) from bench_history').fetchone()[0]
        active = db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0]
        assert benches == 20 and active == 0
    lifecycle = read(batch / 'evaluation_receipts.json')
    assert len(lifecycle['strategies']) == 20 and len(lifecycle['factors']) == 3
    rows = result['accounts']
    names = {'momentum': '纯 12–1 动量', 'acceleration': '动量＋加速度', 'filing': '动量＋申报反应', 'combined': '动量＋加速度＋申报反应', 'benchmark': 'SPY'}
    table = ['| 方案 | 标准净 CAGR | 压力净 CAGR | 标准最大回撤 | 压力最大回撤 |', '|---|---:|---:|---:|---:|']
    for policy in names:
        standard = next(r for r in rows if r['policy'] == policy and r['cost'] == 'standard' and r['claim'] == 'zero')
        stress = next(r for r in rows if r['policy'] == policy and r['cost'] == 'stress' and r['claim'] == 'zero')
        for row in [standard, stress]:
            gross = next(r for r in rows if r['policy'] == policy and r['cost'] == row['cost'] and r['claim'] == 'gross')
            assert abs(gross['calendar_cagr'] - row['calendar_cagr']) < 1e-12 and abs(gross['max_drawdown'] - row['max_drawdown']) < 1e-12
        table.append(f"| {names[policy]} | {standard['calendar_cagr']:.2%} | {stress['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {-stress['max_drawdown']:.2%} |")
    exercised = []
    for row in rows:
        journal = read(Path(row['run_dir']) / 'artifacts/corporate_action_journal.json')
        exercised.extend({'case': row['key'], 'event': a} for a in journal if a['symbol'] in {'WBA.US', 'AMCR.US'} and a['held_size'] > 1e-8)
    year_table = ['| 费用 | 2023 年 4–12 月 | 2024 年 | 2025 年 | 2026 年 1–9 月 |', '|---|---:|---:|---:|---:|']
    for cost in ['standard', 'stress']:
        row = next(r for r in rows if r['policy'] == 'combined' and r['cost'] == cost and r['claim'] == 'zero')
        equity = pd.read_csv(Path(row['run_dir']) / 'artifacts/equity.csv', index_col=0, parse_dates=True).equity
        previous, values = 10000., []
        for _, portion in equity.groupby(equity.index.year):
            end = float(portion.iloc[-1])
            values.append(end / previous - 1)
            previous = end
        year_table.append('| ' + ('标准' if cost == 'standard' else '压力') + ' | ' + ' | '.join(f'{v:.2%}' for v in values) + ' |')
    factor = next(r['result'] for r in screen['results'] if r['factor'] == 'combined' and r['split'] == 'all')
    text = f'''# 较强历史多因子参考：当前合同复核成功

**“动量＋加速度＋SEC 申报反应”在当前原生执行合同下仍取得标准／压力净年化约 40.08%／37.72%，最大日收盘回撤约 23.45%／23.54%。** 它保留为当前较强的美股历史多因子参考。预测稳定性和新的独立验证没有通过，港股缺口也没有消失，**总体研究目标仍未完成，不获得 paper/live 准入**。

这不是发现新赢家，而是重新确认已被观察、已经用于选择参考的方法。原始负面候选、试验选择和后续验证限制全部保留。没有订单、部署、新建经纪模拟账户或运行服务变更，也没有改动既有 forward-paper 文件或发布开关。

## 同合同净收益与回撤

美股 2023-04-03—2026-09-30，初始 USD 10,000，固定历史 495 股队列，原始 42 个实际月末决策，次日开盘。股票方案前十等权、每月最多主动换出一只，缺位和强制失格另外处理；整股、1 倍、只消费可用结算现金、期末清仓。**不是固定 21 日调仓，也不是虚拟目标全部成交。**

{chr(10).join(table)}

标准成本为佣金 30 bp／最低 $1、滑点 10 bp；压力各项加倍。费用变化会影响整股分配、实际持仓和后续限换路径。纯动量压力收益高于标准是两条真实建模持仓路径的结果，不能解释成成本提高带来收益提升。

未知支付日现金按毛额／零估值分别运行，每方案四个成本／估值情景。该批同成本两种估值的结果相同，不能据此宣称未知权益风险已被一般性解决。WBA 已知资本锁定、权利零估值；AMCR 按已补充的法律拆股合同处理。这两项补充事件在本批实际持仓触发数为 {len(exercised)}；净值相同不证明所有公司行动路径都已验证。

合并组合相对加速度臂，标准／压力净年化增加约 1.62／1.52 个百分点，回撤减少约 7.85／8.32 个百分点；相对申报臂，净年化增加约 6.66／4.03 个百分点，回撤减少约 7.03／5.12 个百分点。四种情景均通过本轮历史账户门槛。

## 合并组合的分年净收益

{chr(10).join(year_table)}

分段来自同一个已观察的连续账户，2023、2026 均为部分年度，不能叫独立样本外。更强 ETF 基准及选择偏差、不确定性评价仍应按[下一阶段范围](VALIDATION_PLAN.md)补齐，不把旧报告的其他窗口标题年化直接拿来排名。

## 原方法与来源

价格臂为 2/3 的 12–1 动量百分位加 1/3 的等长窗口加速度百分位；存在合格事件时，价格臂和申报反应各半，无事件则回退到完整价格臂。全部权重和换仓规则沿用旧冻结协议，没有根据本轮收益再调整。

复用 Registry 三项组件、原生 quantlib 组合及受支持的实际持仓 selector，经 hypothesis → 配置 → SignalEngine → backtest → 结果链接 → 实际 SQLite bench。当前包 0.1.18 加本地扩展，不能称为上游官方盈利策略。

Qlib TopkDropout 固定提交 `54355232463878d2eebb91fe0ee5fa7fa1f5976c`，MIT；只作为限换结构参考，未执行其独立回测引擎。NBER 20984 论文实际读取前十页，SEC 申报价格反应代理及等长加速度是本地定义，不复现原论文 CRSP／Compustat 盈利意外账户。详见[来源研究](source_study.md)和[封存来源清单](source_catalog.json)。本轮 X 追加检索没有提供新的相关证据，不声称观看新视频或引用未读取帖子。

## 数据、持仓与账本验收

- 三组增强分数逐值等于旧归档；核对 {screen['original_price_cells_checked']:,} 个原始 OHLC 单元，最大价格误差 {screen['maximum_ohlc_error']:.3g}。恢复的成交量是来源单位研究情景，不是逐笔容量认证。
- 从封存 SEC 索引和历史分片重新选取，{source_audit['admitted_event_cells']:,} 个事件单元完全重建；accepted＋1 小时、90 日准入和完整窗口时钟通过检查。
- 20／20 原生账户完成、20 条真实 SQLite bench；共核验 {result['verification']['selection_sessions']:,} 次选择，逐月主动退出不超过一只。测试包括未成交空缺和行动先于选择，共 12 项通过。
- 在每个账户成功后立即独立重建目标、现金、成交及 NAV：{result['verification']['equity_rows']:,} 行净值、{result['verification']['fills']:,} 笔成交、{result['verification']['target_cells']:,} 个目标单元。最大净值／现金误差分别 {result['verification']['maximum_nav_error']:.3g}／{result['verification']['maximum_cash_error']:.3g} 美元。
- 16 个股票情景与旧原生账户的 ret／equity／drawdown 会计列一致，核心逐笔成交字段也全部一致；新增 SPY 四项为当前合同基准。隐含篮子 benchmark／active-return 展示列不混称真实账户变化。

## 好的历史账户与未通过的研究条件

组合全池 Rank IC={factor['ic_mean']:.4f}、IR={factor['ir']:.4f}、正 IC 比例 {factor['ic_positive_ratio']:.2%}，未达到原生研究技能的稳定性参考。五组无成本标签累计值约 1.3486、1.4878、1.5423、1.5394、1.6977，中间仍不单调；回放段 IC 仅约 0.0064。分组诊断不是可成交多空收益。

因此本轮确认的是较强的集中现金账户历史参考，不能把它反过来当成全池因子有效、独立验证或真实经纪执行的证明。全部 20 个策略和 3 个因子的本批研究记录 disabled，假设保留 exploring，源头预测失败不删除。既有港股的短池、税费和披露数据问题不能用这份美股成绩替代。

[冻结协议](protocol.json)、[全部账户和旧结果逐项对比](results.json)、[预测与输入核对](screen_summary.json)、[验收摘要](verification.json)、[封存](completion.json)。原始输入、源码对象、逐账户回执及账本在 ignored runtime，入口由散列清单索引。已有目录不可覆盖；在独立位置按 prepare.py、capture_sources.py、audit_event_inputs.py、run_native.py、verify.py、report.py 重放，原生参数 `--prepared inputs_v1 --batch accounts_v1`；来源散列不符应停止核对。
'''
    (HERE / 'README.md').write_text(text)
    files = [*HERE.glob('*.py'), *[HERE / n for n in ('protocol.json', 'source_catalog.json', 'source_study.md', 'VALIDATION_PLAN.md', 'screen_summary.json', 'results.json', 'verification.json', 'README.md')]]
    save(HERE / 'completion.json', {'primary_native_accounts': 20, 'actual_bench_rows': benches, 'prior_stock_accounts_reconciled': 16,
         'core_fill_parity_accounts': 16, 'factor_analysis_calls': 21, 'tests_passed': 12,
         'historical_account_gate': True, 'full_pool_predictive_gate': False, 'independent_oos': False,
         'all_research_records_disabled': True, 'verification': result['verification'], 'event_input_audit': source_audit,
         'new_contract_events_exercised': exercised, 'files': {str(p): sha(p) for p in files},
         'broader_goal_complete': False, 'orders_submitted': 0, 'services_changed': 0})
    print('REPORT_SEALED', len(files), 'files; historical reference retained', flush=True)


if __name__ == '__main__':
    main()
