"""Publish only inspected native-account and coverage evidence."""
from pathlib import Path
import sqlite3
from common import HERE, ROOT, PRIOR, read, save, sha

def main():
    acquisition = read(HERE / 'acquisition.json')
    admission = read(HERE / 'monthly_admission.json')
    result = read(HERE / 'results.json')
    verified = read(HERE / 'verification.json')
    checks = read(HERE / 'causality.json')
    accounts = verified['accounts']
    failures = verified['failed_accounts']
    assert len(accounts) + len(failures) == len(result['accounts'])
    out = HERE / 'runtime/monthly_accounts_v1'
    for p, digest in read(out / 'source_manifest.json').items():
        assert sha(ROOT / p) == digest
        assert sha(out / 'owner_sources' / p) == digest
    db = sqlite3.connect((out / 'strategy_store.db').as_uri() + '?mode=ro', uri=True)
    benches = db.execute('select count(*) from bench_history').fetchone()[0]
    artifacts = db.execute('select status,count(*) from artifacts group by status').fetchall()
    assert all(status == 'disabled' for status, _ in artifacts)
    assert benches == sum(a['bench']['status'] == 'recorded' for a in accounts)
    summary = {
        'period': read(HERE / 'protocol.json')['period'],
        'source_rows': sum(r['rows'] for r in acquisition['receipts']),
        'source_symbols': len(acquisition['receipts']),
        'missing_minutes': sum(r['missing_minutes'] for r in acquisition['receipts']),
        'continuous_year_admitted': admission['continuous_year_admitted'],
        'monthly_accounts': len([a for a in accounts if a['period'] != 'control']),
        'attempted_native_accounts': len(result['accounts']),
        'failed_native_accounts': [a['key'] for a in failures],
        'old_period_controls': len([a for a in accounts if a['period'] == 'control']),
        'admitted_months': [r['period'] for r in admission['months'] if r['admitted']],
        'excluded_months': [r['period'] for r in admission['months'] if not r['admitted']],
        'actual_SQLite_benches': benches,
        'successful_no_trade_accounts_without_bench': [a['key'] for a in accounts if a['bench']['status'] != 'recorded'],
        'disabled_artifacts': sum(n for _, n in artifacts),
        'NAV_rows_audited': sum(a['equity_rows'] for a in accounts),
        'fills_audited': sum(a['fill_count'] for a in accounts),
        'max_NAV_error': max(a['max_nav_error'] for a in accounts),
        'max_cash_error': max(a['max_cash_error'] for a in accounts),
        'all_sessions_end_flat': all(a['all_sessions_end_flat'] for a in accounts),
        'source_reproduction': False, 'independent_oos': False, 'production_eligible': False,
        'all_five_directions_fully_validated': False, 'orders_submitted': 0, 'services_changed': 0,
        'tests': (HERE / 'tests.log').read_text().strip().splitlines()[-1],
    }
    summary['monthly_descriptive_results'] = {}
    for cost in ['standard', 'stress']:
        rows = [a for a in accounts if a['period'] != 'control' and a['cost'] == cost]
        summary['monthly_descriptive_results'][cost] = {
            'completed_months': len(rows), 'positive_months': sum(a['total_return'] > 0 for a in rows),
            'negative_months': sum(a['total_return'] < 0 for a in rows),
            'min_monthly_return': min(a['total_return'] for a in rows),
            'max_monthly_return': max(a['total_return'] for a in rows),
            'newly_evaluated_months': [a['period'] for a in rows if a['period'] != '2026-09'],
            'new_months_all_negative': all(a['total_return'] < 0 for a in rows if a['period'] != '2026-09'),
            'not_independent_or_compounded_portfolio': True}
    save(HERE / 'summary.json', summary)
    prior_complete = read(PRIOR / 'completion.json')
    assert sha(PRIOR / 'results.json') == prior_complete['result_sha256']
    assert sha(PRIOR / 'orb_verification.json') == prior_complete['orb_verification_sha256']
    table = []
    for month in admission['months']:
        values = [next((a for a in accounts if a['period'] == month['period'] and a['cost'] == cost), None) for cost in ['standard', 'stress']]
        if not month['admitted']:
            table.append(f"|{month['period']}|缺分钟柱，未运行|—|—|—|")
        elif not all(values):
            failed = [a for a in failures if a['period'] == month['period']]
            assert len(failed) == 2
            table.append(f"|{month['period']}|持仓报价无效，原生失败|—|—|—|")
        else:
            std, stress = values
            assert std and stress
            table.append(f"|{month['period']}|{std['total_return']*100:.4f}%|{stress['total_return']*100:.4f}%|{abs(std['max_drawdown'])*100:.4f}% / {abs(stress['max_drawdown'])*100:.4f}%|{std['closed_trades']} / {stress['closed_trades']}|")
    text = f'''# 开盘突破：补充一年分钟数据后的原生月度研究

本轮补到 **{summary['source_rows']:,} 根真实分钟柱、九个原有条件样本**，覆盖暖身 2025-09-23 至 2026-09-30。12 个月连续账户因 **{summary['missing_minutes']} 根缺失分钟柱**未准入；缺失没有补成零、平盘或无交易。

在查看新账户收益前另行冻结覆盖规则：逐月检查同九只股票、整月加前五个交易日的分钟网格；全部完整才进入独立的月度账户。共准入 **{len(summary['admitted_months'])} 个月**，另 **{len(summary['excluded_months'])} 个月**保留数据缺口，其中 2026 年 9 月已经在原批次观察过。每月从 USD 10,000 重新开始，标准／压力成本均保持原值，不能拼接这些账户、复利或年化成一年收益。

|月份|标准月净收益|压力月净收益|标准 / 压力最大回撤幅度|标准 / 压力完整交易|
|---|---:|---:|---:|---:|
{chr(10).join(table)}

## 方法与条件

沿用原始九只样本 AAL、DXC、F、FMC、LUMN、NWL、PCG、VFC、XRAY；这是后期低价筛选和分钟完整性选择得到的固定池，包含形成期前视／生存条件，不是动态全市场、原 495 只队列或独立样本外。数据覆盖筛选也会改变条件样本，不能外推被排除月份。

策略源码与[原分钟适配](../github_candidates_data_20261110_v2/orb_signal.py)逐字节相同；前 15 分钟高点、涨幅、量、MACD、风险额、止损及退出阈值均未优化。标准佣金单边 30bp／最低 USD1、滑点 10bp；压力全部翻倍。使用整股、可用现金和原生卖款结算。退出仍是冻结的 15:45 规则，核验特别包含提前收市日；全部账户逐日末空仓检查结果为 **{summary['all_sessions_end_flat']}**。24 条已有条件分红合同单独归档，若出现有持仓公司行动则独立审计会停止，不假定分红可忽略。

原生 OHLC 校验仍会剔除结构异常柱，沿用先前适配约定，原始字节保留、每账户删除数量列于 verification.json；原始网格通过并不等于校验后无缺口。这些是条件数据上的账户结果，没有证券身份、行情历史版本或容量认证。

辅助核对九只股票共 2,313 个交易日的分钟末价与另一冻结日线名义收盘价，均未出现超过 1% 的差异；收盘竞价、汇总和数据版本仍可能不同。这项核对没有替换任一成交价，详见 daily_close_reconciliation.json。

底层为本地 Vibe-Trading 0.1.18 加现有原生扩展，路径为 hypothesis → config → SignalEngine → native backtest → link → 实际 SQLite bench。不是上游官方策略认证。共尝试 **{len(result['accounts'])} 个账户**，实际完成 **{len(accounts)} 个原生账户**，另 **{len(failures)} 个失败**；库中 **{benches} 条 bench**，{summary['disabled_artifacts']} 个登记全部 disabled；无交易账户会按原生规则跳过 bench，详见 summary.json，不能算成已记录的盈利实验。

八月标准／压力账户持有 DXC 时遇到 2026-08-19 结构异常柱。校验删除该柱后，原生引擎以 `MISSING_HELD_SECURITY_BAR` 失败，失败账户没有收益或 bench。这与原始网格缺失分开保留；定点补查结果见 targeted_recheck.json，没有改高低价、忽略该标的或放宽持仓保护来继续账户。

## 核验

独立逐笔核对 **{summary['NAV_rows_audited']:,} 行 NAV、{summary['fills_audited']} 笔成交**，覆盖价格、整股、滑点、费用、资金锁定与净值。最大 NAV / 现金误差为 {summary['max_NAV_error']:.3g} / {summary['max_cash_error']:.3g} USD。两个旧月份控制的六个财务文件均与原批次字节一致。{len(checks['checks'])} 个截断时点、108 个股票观测的指标与空仓决策逐项完全一致；这是计算因果性抽核，不能证明全部状态或源数据时点性。相关测试：**{summary['tests']}**。

## 本次结论与未完成范围

本轮完成了可取得数据的扩展、严格连续窗口拒绝、覆盖合格月份的冻结账户和独立账务核验；没有取得策略晋级或独立盈利证明。月度收益为负的结果全部保留。

新增且成功完成的七个月，在标准与压力成本下全部为负；唯一正收益月份仍是已观察过的九月。因此，原先一个月／四次交易的正收益没有在这次扩展中得到稳定性支持。只拒绝当前样本、费用和分钟适配，不据此断言所有开盘突破策略无效，也不将缺失／失败的四个月计作亏损或零收益。

原始秒线／限价突破复现仍缺前市快照、秒级更新、历史订单撮合证据。[长桥历史 K 线文档](https://open.longbridge.cn/docs/quote/pull/history-candlestick)支持按日期查询和每次最多 1,000 根的切分；当前 SDK 的 depth(symbol)、trades(symbol,count) 没有历史日期参数，尚无准入的长历史报价／逐笔数据。订单簿策略仍无收益账户，也没有用 K 线伪造 bid/ask 或队列。

其余 Alpha158、Alpha101 和固定配对的[补数研究](../github_candidates_data_20261110_v2/README.md)及负结果保持原样。所有五个方向的完整数据与执行复现仍未全部完成；本轮未下单、部署或修改运行服务。

证据入口：[原冻结计划](protocol.json)、[数据获取](acquisition.json)、[连续窗口与月度准入](monthly_admission.json)、[账户与 bench](results.json)、[独立核验](verification.json)、[计算时钟抽核](causality.json)、[摘要](summary.json)。原始行情、来源归档、实际 run_dir 和 SQLite 位于忽略的 runtime/，凭据未复制。
'''
    (HERE / 'README.md').write_text(text)
    files = [p for p in HERE.iterdir() if p.is_file() and p.suffix in {'.py', '.json', '.md'} and p.name != 'completion.json']
    save(HERE / 'completion.json', {'scope': 'Supplemental conditional monthly native research; full continuous/source execution research incomplete', 'summary_sha256': sha(HERE / 'summary.json'), 'files': {p.name: sha(p) for p in sorted(files)}, 'production_eligible': False, 'orders_submitted': 0})
    print('REPORT', summary, flush=True)

if __name__ == '__main__':
    main()
