"""Publish reconciled native evidence; no strategy, source or account mutation."""
from datetime import datetime, timezone
from pathlib import Path
import os

from common import HERE, read, save, sha


def main():
    assert not (HERE / 'results.json').exists()
    p = read(HERE / 'protocol.json')
    native = read(HERE / 'native_results.json')
    verified = read(HERE / 'native_verification.json')
    source = read(HERE / 'independent_source_audit.json')
    cash = read(HERE / 'independent_cash_audit.json')
    tests = read(HERE / 'test_receipt.json')
    documents = read(HERE / 'source_metadata.json')
    assert native['attempts'] == native['completed_accounts'] == native['actual_initial_benches'] == 4
    assert verified['completed_accounts'] == verified['actual_initial_benches'] == 4
    assert source['status'] == cash['status'] == 'passed'
    assert source['checks_failed'] == 0 and source['actual_Anticor_selector_calls'] == 84
    assert cash['total_native_NAV_rows_checked'] == 3508
    assert tests['actual_exit_code'] == tests['failed'] == tests['errors'] == tests['skipped'] == 0
    assert documents['native_DocReader_calls'] == 0 and documents['reused_parent_native_DocReader_calls'] == 13
    assert all(r['actual_exit_code'] == 0 for r in read(HERE / 'process_receipts.json').values())
    for group in ['owners', 'inputs', 'risk_inputs']:
        for file, digest in read(HERE / 'implementation_freeze.json')[group].items():
            assert sha(file) == digest, file
    for file, digest in p['original14financial_files_exact'].items():
        assert sha(file) == digest, file
    rows = {r['key']: r for r in native['accounts']}
    assert not any(r['meets_50_25'] for r in native['accounts'])
    differences = {
        cost: dict(calendar_cagr=rows['anticor_' + cost]['calendar_cagr'] - rows['baseline_' + cost]['calendar_cagr'],
                   max_drawdown=rows['anticor_' + cost]['max_drawdown'] - rows['baseline_' + cost]['max_drawdown'])
        for cost in p['costs']
    }
    result = dict(status='closed_historical_goal_rejected', account_results=native,
        comparison_to_same_cost_original=differences,
        actual_attempts=4, actual_initial_benches=4, distinct_candidate_strategies=1,
        baseline_cost_controls=2, actual_candidate_accounts=2,
        distinct_tests_passed=tests['distinct_tests'],
        actual_native_math_preflight_calls=9, preaccount_checks=len(read(HERE / 'independent_source_audit_preaccount.json')['checks']),
        final_source_checks=len(source['checks']), actual_selector_calls=84,
        actual_NAV_rows_reconciled=3508,
        actual_fills_reconciled=sum(a['actual_fill_count'] for a in cash['audits']),
        native_source_DocReader_calls=0, reused_parent_source_DocReader_calls=13, original_financial_files_exact=14,
        new_Registry=0, new_FA=0, independent_OOS=False,
        new_market_requests=0, new_SEC_requests=0, new_news_requests=0,
        new_dividend_requests=0, new_action_requests=0,
        related_input_admission='asset_turnover_source_admission_native_20261118_v1:strict33-39stocks/month<50;noATO/FA/accounts',
        orders=0, services_changed=False, goal_complete=False)
    save(HERE / 'results.json', result)

    def cell(key):
        r = rows[key]
        return f"{100*r['calendar_cagr']:.2f}% / {abs(100*r['max_drawdown']):.2f}%"

    standard = rows['anticor_standard']
    stress = rows['anticor_stress']
    report = f"""# Anticor 原生账户研究结果

固定 Git Python30 规则加预先声明的本地适配及数学等价的稳定算术，已完成原生账户链和独立复核。
标准成本年化 **{100*standard['calendar_cagr']:.2f}%**、最大回撤 **{abs(100*standard['max_drawdown']):.2f}%**；
双倍成本年化 **{100*stress['calendar_cagr']:.2f}%**、最大回撤 **{abs(100*stress['max_drawdown']):.2f}%**。
本轮未达到年化至少50%、最大回撤不超过25%的目标。原34.40%／19.98%基准保留。

| 方案 | 标准成本：年化 / 最大回撤 | 双倍成本：年化 / 最大回撤 |
|---|---:|---:|
| 原多因子基准 | {cell('baseline_standard')} | {cell('baseline_stress')} |
| Anticor 配置 | {cell('anticor_standard')} | {cell('anticor_stress')} |

同档成本相对基准，Anticor 年化差分别为
{100*differences['standard']['calendar_cagr']:+.2f}、{100*differences['stress']['calendar_cagr']:+.2f}个百分点。
这是一个新配置机制的两个成本账户，加两个基准账户，不是四种独立策略。

## 账户合同与方法

沿用 USD10,000、2023-04-03至2026-09-30、877个NAV交易日、固定2022年美股495只候选及原执行继承证券。
整股现金账户、原T+2/T+1、无杠杆、全部排除现金分红。标准单边佣金0.3%／最低USD1，滑点0.1%；压力成本各项加倍。
日历年化只由实际原生 equity.csv 按原完整窗口计算；原生252bar年化仍单列保存在bench和native_verification。

保留原Registry多因子排名、实际持仓Top10/drop1和0.5–1预算。
每个月末针对当次真实选择的10只股票，从同一历史起点以均匀权重独立重播固定30期转移规则，处理最后已知收盘后取下一期目标，实际账户仅月度调仓。
日内重播仅产生权重，不计算影子账户财富。所有实际成交、费用和NAV由原生回测产生。

[固定Git源码](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/anticor.py)
使用ratio、current-i/old-j相关方向、无价格漂移；
[来源作者论文](https://www.cs.technion.ac.il/~rani/el-yaniv-papers/BorodinEG03.pdf)
使用log、old-i/new-j及收盘漂移。这里固定Git Python分支，不混用论文规则，也不复现论文收益。
FMIT全文保留，仅独立实现数学；未导入执行源包或发送外部反馈。

旧的60行完整矩阵存在未知时不转移，最终60行未知则停止为UNKNOWN；不补1、前填或压缩日历。
负方差屏蔽和无穷相关拒绝是明示的本地数值守卫。v2用“无转出者留存＋收到的转入”替代浮点相消，保持同一claims及每donor全量转出；权重不漂移、不归一化、不裁剪；
月度换池各次重播、历史完整矩阵守卫及整股执行均属本地适配。

## 实际验证

- {tests['distinct_tests']}项实际测试通过；3个预声明时点的full/future/prefix共9次原生权重调用一致。
- 复用父v1的13次实际DocReader全文证据，本次新增调用0；独立预审和最终审计通过，最终复核84次真实持仓selector调用。
- 四次hypothesis/config/scaffold/SignalEngine/backtest/link均成功，实际SQLite initial bench四条；四个研究artifacts禁用、四个hypotheses因50/25目标失败而保留拒绝记录。
- 3508行实际NAV／现金记录、{result['actual_fills_reconciled']}次实际成交完成价格、费用、结算、持仓和收盘标记复核；原14份财务文件SHA逐字一致。
- 新Registry定义0、FA0：本项是既有多因子选股的配置机制，不新增横截面预测因子。

父v1的合成审计样例错误及两个真实数值失败账户均单独保留；v1 Anticor完整收益为UNKNOWN。v2只修复 mathematically equivalent 转移算术，未调策略参数、阈值、费用、窗口或claims；该修复不计为新独立alpha。
本轮未新增行情、SEC、新闻、分红或公司行动采集，未下单或更改交易服务。

## 限制与相关数据结案

这是反复研究的同一历史窗口，不是独立样本外证据。固定2022候选池、当前版本行情、历史身份与事件支持边界仍然存在。
源码数学正确、测试通过和原生bench完成，不代表未来盈利或可部署。

资产周转改善另见 [严格输入准入结案](../asset_turnover_source_admission_native_20261118_v1/README.md)：
每月33–39只股票低于50只门槛，未计算ATO、未做FA或账户；没有将总资产替换为源经营资产分母。

关键文件：protocol.json、protocol_interpretation.json、native_results.json、native_verification.json、
independent_source_audit_preaccount.json、independent_source_audit.json、independent_cash_audit.json、
strategy_store_closed.sqlite、process_receipts.json、evidence_manifest.json。
"""
    (HERE / 'README.md').write_text(report)
    print('ANTICOR_REPORT_WRITTEN', flush=True)


if __name__ == '__main__':
    main()
