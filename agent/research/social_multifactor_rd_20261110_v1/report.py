"""Publish inspectable local results and seal actual native lifecycle state."""
from pathlib import Path
import sqlite3
from common import HERE, read, save, sha


def main():
    result = read(HERE / 'results.json')
    protocol = read(HERE / 'protocol.json')
    screen = read(HERE / 'screen_summary.json')
    rows = result['accounts']
    assert len(rows) == 16 and all(r['complete'] for r in rows)
    assert not any(d['historical_candidate'] for d in result['decisions'].values())
    counts = []
    for name in ('accounts_v1', 'accounts_v2', 'accounts_v3'):
        batch = HERE / 'runtime' / name
        accounts = read(batch / 'accounts.json')
        with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
            benches = db.execute('select count(*) from bench_history').fetchone()[0]
            enabled = db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0]
            assert benches == len(accounts) and enabled == 0, (name, benches, enabled)
        counts.append({'batch': name, 'attempts': len(accounts), 'actual_bench_rows': benches,
                       'primary_comparable_accounts': len(accounts) if name == 'accounts_v3' else 0,
                       'all_artifacts_disabled': True})
    assert sum(r['attempts'] for r in counts) == 40
    evaluation = read(HERE / 'runtime/accounts_v3/evaluation_receipts.json')
    assert len(evaluation['strategies']) == 16
    names = {'momentum': '动量对照', 'defensive2': '动量＋低波动', 'liquidity3': '动量＋低波动＋Amihud', 'benchmark': '指数 ETF 对照'}
    def table(market):
        output = ['| 方案 | 标准净 CAGR | 标准最大回撤 | 双倍成本净 CAGR | 双倍成本最大回撤 |',
                  '|---|---:|---:|---:|---:|']
        for policy in protocol['markets'][market]['policies']:
            standard = next(r for r in rows if r['market'] == market and r['policy'] == policy and r['cost'] == 'standard')
            stress = next(r for r in rows if r['market'] == market and r['policy'] == policy and r['cost'] == 'stress')
            output.append(f"| {names[policy]} | {standard['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {stress['calendar_cagr']:.2%} | {-stress['max_drawdown']:.2%} |")
        return '\n'.join(output)
    text = f'''# 补充数据后的多因子原生研究

本批完成数据补充、一个新原生因子、两个固定多因子组合、108 项预测诊断与 16 个完整主账户。**四个市场／组合方案均未通过冻结的完整准入，收益与回撤总目标尚未完成。** 新因子为 Amihud 非流动性，仍处于 research；本批全部策略及因子已禁用，失败记录和 bench 保留。没有订单、部署或推送。

这是本地研究实现，使用 Vibe-Trading 原生 Registry、quantlib 等权组合、factor_analysis，以及 hypothesis → 配置 → SignalEngine → backtest → 链接 → SQLite bench 的实际流程。不是上游官方盈利策略，也不是原论文收益复现。

## 港股：2021-01-04 至 2026-09-30

初始 HKD 100,000，十只固定股票，股票方案 Top 3、预算 80%；2800.HK 对照预算 100%。按整手、结算现金、原生股息／FX 时钟和期末清仓建模。

{table('HK')}

第三因子在标准成本下比二因子增加约 0.84 个百分点年化，但双倍成本下减少约 0.79 个百分点，回撤也更大。二因子的 2024 年起回放段累计收益落后指数；三因子标准成本回放领先，但压力成本回放落后约 2.40 个百分点。因此不能只看全窗年化就通过准入。

## 美股：2023-04-03 至 2026-09-30

初始 USD 10,000，495 只固定历史股票，Top 10、预算 100%；SPY 对照同为 100%。整股、结算现金、已冻结公司行动和期末清仓。

{table('US')}

两个多因子组合均落后同池动量和 SPY。低回撤伴随明显收益损失，本批不采用为替代。

## 方法、成本与数据

三种股票方案都使用全部三因子共同可观察池，每 21 个实际交易日决策，次日开盘；权重为截面百分位名次等权。预测标签分别为 5／21／63 个交易日，与账户 21 日调仓周期分开。因子诊断不根据观察结果改方向；原生账户为事先声明的解释性实验，诊断失败不会自动变成已通过筛选的模型。

US 恢复了同源完整成交量与名义价格预热，特征从 2020 年开始。重叠执行报价最大相对误差 {screen['data_quality']['US']['maximum_nominal_quote_relative_error']:.3g}；账户窗口共同可观察股票数 {screen['data_quality']['US']['eligible_assets_min']}–{screen['data_quality']['US']['eligible_assets_max']}。价格单位仍是研究来源情景，未证明交易所逐笔成交量或容量。

HK 使用 2018 年起的原生因果股息特征及未知行动分段屏蔽，账户延伸至 2021 年；共同池每天 9–10 只。已知公司行动由原生账户处理，未知持仓行动不能静默跳过。

标准成本沿用冻结合同：US 佣金成交额 30 bp／最低 $1，HK 全包费 50 bp／最低 HK$15，两者滑点均 10 bp；压力成本各项加倍。未加入现金利息、额外个人税或容量收益。港股沿用冻结发行人股息／FX 情景，尚非券商到账认证；进一步税率敏感性仍未完成。US 未知到账款零估值，WBA 已知并购资本锁定、或有权利零估值，不作为可用现金。

## 因子与来源

新增 `core_equity_amihud_22` 使用同币种成交额与行动感知收益，完整 22 日窗口。来源为 [NYU V-Lab](https://vlab.stern.nyu.edu/docs/liquidity/ILLIQ-HIST)，是本地实现。与低波动、动量的平均秩相关绝对值在 US 小于 0.28、HK 小于 0.13，但低相关性没有转化为稳定增量收益。

108 项诊断中只有同一个动量信号在 63 日全窗的两条等价口径过线；新增因子与多因子组合均未过冻结门槛。尤其 21 日的训练段与回放段稳定性不足，不翻转方向救活。

GitHub 固定到 Stefan Jansen 仓库具体提交，取得 MIT 文件；YouTube 仅取得元数据，另阅读主持方公开作者逐字稿；X 返回 403，没有读取帖子；抖音仅读取公开说明，没有视频字幕或可认证收益。[来源学习与公式差异](source_study.md)、[来源字节清单](sources.json)明确区分访问层级。

## 实际验收与保留错误

主批次 accounts_v3：16／16 实际原生成功、16 条 SQLite bench。独立审计 {result['verification']['equity_rows']:,} 行净值、{result['verification']['fills']:,} 笔成交、{result['verification']['target_cells']:,} 个目标单元；最大净值／现金误差分别 {result['verification']['maximum_nav_error']:.3g}／{result['verification']['maximum_cash_error']:.3g}。新增因子及 Registry 测试 23 项通过。

此前 24 次运行因本批配置编排错误不满足冻结时钟：港股评估窗口继承错误，以及两个市场的首个前日决策被加载起点裁掉。它们全部保留原始 bench、标记 rejected 并禁用，排除主比较。修复只恢复原定加载／评估时钟，不改变信号、股票池、成本或权重。最终每个账户立即通过独立目标／现金／净值审计后才继续下一项。累计 40 次运行不等于 40 个可比实验。

历史固定池、数据修订、身份／退市覆盖、股息到账和税率、独立验证均有边界。这里的训练／回放日期都已被观察，不能称独立样本外；没有候选获准 paper 或 live。后续应扩展来源独立的因子与点时数据合同，继续保留失败，不能对本批权重反复搜索后宣称找到了稳定收益。

## 冻结证据与复现

[协议](protocol.json)、[全部结果](results.json)、[诊断摘要](screen_summary.json)、[独立审计摘要](verification.json)、[最终信号时钟修复](signal_clock_repair.json)、[封存](completion.json)。数据、原始来源和逐账户回执保存在 ignored runtime，JSON 清单给出路径和 SHA-256。

已有目录不可覆盖。研究重放须在保留历史证据的独立目录准备；流程依次为 `capture_sources.py`、`prepare.py`、`repair_signal_clock.py`、`run_native_v2.py --prepared inputs_v5 --batch accounts_v3`、`verify.py`、`report.py`。冻结来源若散列不同，应停止并报告，不用新下载内容覆盖旧版本。
'''
    (HERE / 'README.md').write_text(text)
    files = [*HERE.glob('*.py'), HERE / 'protocol.json', HERE / 'sources.json', HERE / 'source_study.md',
             HERE / 'screen_summary.json', HERE / 'results.json', HERE / 'verification.json', HERE / 'README.md',
             HERE / 'signal_clock_repair.json']
    save(HERE / 'completion.json', {'primary_complete_accounts': 16, 'native_attempts': 40, 'excluded_clock_accounts': 24,
         'batches': counts, 'native_factor_and_registry_tests': 23, 'verification': result['verification'],
         'files': {str(p): sha(p) for p in files}, 'broader_goal_complete': False,
         'independent_oos': False, 'production_eligible': False, 'orders_submitted': 0, 'services_changed': 0})
    print('REPORT_WRITTEN', 'primary=16', 'attempts=40', 'excluded=24', flush=True)


if __name__ == '__main__':
    main()
