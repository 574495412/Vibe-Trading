"""Seal primary results, supporting ablation and conditional evidence boundaries."""
from pathlib import Path
import sqlite3
from common import HERE, ROOT, read, save, sha


def main():
    result = read(HERE / 'results.json'); validation = read(HERE / 'validation.json')
    ablation = read(HERE / 'ablation/results.json'); screen = read(HERE / 'screen_summary.json')
    uncertainty = read(HERE / 'uncertainty.json')
    for graph in [result['audit_sources'], validation['files'], uncertainty['files'], ablation['source_hashes']]:
        for path, digest in graph.items(): assert sha(path) == digest, path
    assert len(result['accounts']) == 32 and len(ablation['accounts']) == 8
    assert all(not d['historical_candidate'] for d in result['decisions'].values())
    for batch, expected in [(HERE / 'runtime/accounts_v1', 32), (HERE / 'ablation/runtime/accounts_v1', 8)]:
        with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
            assert db.execute('select count(*) from bench_history').fetchone()[0] == expected
            assert db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0] == 0
    def table(market):
        lines = ['| 规则／应收情景 | 标准净年化 | 压力净年化 | 标准最大回撤 | 压力最大回撤 |', '|---|---:|---:|---:|---:|']
        cases = [('纯总动量', 'momentum', 'zero', result), ('总动量＋日内动量', 'day2', 'zero', result),
                 ('总动量＋日内动量＋低波动，zero', 'day3', 'zero', result)]
        if market == 'US': cases += [('同上，gross', 'day3', 'gross', result)]
        cases += [('总动量＋低波动，支持性对照', 'defensive2', 'zero', ablation),
                  ('SPY' if market == 'US' else '2800.HK', 'benchmark', 'zero', result)]
        for title, policy, claim, owner in cases:
            standard, stress = [next(r for r in owner['accounts'] if r['market'] == market and r['policy'] == policy and r['claim'] == claim and r['cost'] == cost) for cost in ['standard', 'stress']]
            lines.append(f"| {title} | {standard['calendar_cagr']:.2%} | {stress['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {-stress['max_drawdown']:.2%} |")
        return '\n'.join(lines)
    ic = ['| 市场 | 日内因子all IC／IR | 重放IC／IR |', '|---|---:|---:|']
    for market in ['US', 'HK']:
        all_row, replay = [next(r['result'] for r in screen['results'] if r['market'] == market and r['factor'] == 'core_equity_intraday_momentum_252_21' and r['horizon'] == 21 and r['split'] == s) for s in ['all', 'replay']]
        ic.append(f"| {market} | {all_row['ic_mean']:+.6f}／{all_row['ir']:+.4f} | {replay['ic_mean']:+.6f}／{replay['ir']:+.4f} |")
    intervals = []
    for cost in ['standard', 'stress']:
        row = next(r for r in uncertainty['results'] if r['market'] == 'US' and r['policy'] == 'day2' and r['benchmark'] == 'momentum' and r['cost'] == cost)
        ci = next(v for v in row['result']['intervals'] if v['family_size'] == 32)
        intervals.append(f"{'标准' if cost == 'standard' else '压力'}成本增量{row['result']['cagr_spread']*100:+.6f}个百分点，区间[{ci['cagr_spread_lower']*100:+.2f}, {ci['cagr_spread_upper']*100:+.2f}]")
    v, av = result['verification'], ablation['verification']
    text = f'''# 日内分量动量：港美股原生多因子研究

**观察到局部历史收益／回撤改善，但没有组合取得联合晋级资格。** 美股双因子通过冻结的点估计经济门槛，压力成本相对纯动量的年化优势却仅约0.001164个百分点，配对区间跨零，预测稳定性也未通过。港股三因子标准成本改善较明显，压力增量弱，历史重放仍未满足全部要求。

本批完成108次原生因子诊断、32个预声明主账户及8个事后支持性归因对照，均有实际SQLite bench和逐账户核验。17项因子／Registry测试通过。没有改原组合方向或权重救回失败，没有下单、部署或修改运行服务。

## 规则、来源与原生边界

新增研究组件core_equity_intraday_momentum_252_21：231个完整日开收到收盘比值的乘积减一，跳过最近21个交易日，正方向。与总回报12–1动量等权排名，再预先增加低波动形成三因子。所有方案共用三成分有效资格；日内分量仅用于选股，账户一直承担完整持仓期，绝不把拆出的日内收益当成可直接收割的账户利润。

来源见[来源审计](source_study.md)。原生read_document读取作者19页会议材料，GitHub两个项目固定提交只作代码／概念审计，未复制或执行其引擎。SSRN／期刊全文受403限制，官方YouTube入口已确认但视频抓取被节流，未声称读取完整视频或字幕。本实现是交易日／现金多头适配，不能叫论文的精确复现。

本地版本0.1.18、HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64加本地扩展；上游版本未升级。所有者为factor-research、multi-factor、strategy-dev-manager以及Registry、combination、SignalEngine、backtest和策略库实现。主收益走hypothesis→配置→SignalEngine→backtest→link→实际bench；输入、核验和报告没有替代原生账户引擎。Core库由49增至50项，新增组件保持research。

## 美股：同合同账户

2023-04-03至2026-09-30，本金USD10,000，固定495股票队列，前十等权100%目标。42个真实月末决策、下一交易日开盘、实际持仓TopK dropout、最多一次主动替换、整股、原生结算现金、公司行动和期末平仓。标准佣金30bp／最低USD1、滑点10bp，压力各项翻倍。净年化按365.25／日历跨度，回撤含初始本金；原生252-bar年化另存。

{table('US')}

M与SPY共八个成本／应收控制的完整ret、equity、drawdown路径与前批归档一致。纯动量压力年化高于标准并非成本变少，而是资金／整股约束改变后续实际持仓；每条路径的实际成交、费用、现金和NAV都已独立核对。

美股三因子的CTLT及EA现金合并应收没有确认付款时钟：gross保留HKD以外的美元已知金额估值并锁定，zero作零估值，均不是可花现金或实际损失／入账证明。实际为CTLT USD1,206.50、EA USD1,050，金额和未确认到账必须分开理解。这解释两行结果的重要差别；不挑较好情景宣称有效，也不把情景当成真实未来收益的严格上下界。

## 港股：同合同账户

2021-01-04至2026-09-30，本金HKD100,000，固定十股，前三等权80%目标；2800.HK为100%、500股整手。69个月末决策，沿用同一实际持仓dropout、T+2、前日量0.1%容量上限、股息／FX时钟及未知行动边界。标准综合费50bp／最低HKD15、滑点10bp，压力翻倍。与先前全额换仓实验的规则不同，必须与本批对照比较，不能把规则变化全部算作新因子收益。

{table('HK')}

归因对照是在看到主结果后固定并补跑的8个账户，沿用主批次完全相同的共同资格、日期、原始报价、资金与费用，只取原生总动量＋低波动等权。它不是新增主候选、独立样本外或改过的成功门槛。港股三因子相对该对照，标准年化增量约2.51个百分点、回撤幅度减少2.88个百分点；压力年化只多约0.008801个百分点，回撤幅度减少3.89个百分点。支持历史风险权衡有改善，不能确认稳健收益增量。

三因子实际日均股票敞口标准／压力约61.22%／54.82%，支持性对照约55.59%／53.49%；目标预算并非实际持仓敞口，比较仍包含成交与资金路径影响。其压力历史重放收益33.76%低于2800.HK的54.26%，因此经济门槛未全部通过。

## 因子与统计结论

5／21／63交易日为不重叠前瞻标签，不是月末调仓周期。全部108次Registry/factor_analysis保留all／形成／历史重放切片、IC序列和分组曲线；分组是无费用标签诊断，不是账户收益。主21日标签的日内组件如下：

{chr(10).join(ic)}

港股截面仅十股，较高IC仍需看IR与切片。两种组合在两市场均未达到形成／重放全部成分的稳定性门槛，不据结果翻转符号、重学权重或挑一个更好标签周期晋级。

另对全部主要零估值组合做16组**结果后解释性**原生配对循环分块统计：固定6个月块、每组100,000次，32项局部比较的尾部敏感性；方法沿用前批原生实现，不是新改的主验收门槛。美股双因子相对动量：{'; '.join(intervals)}，均跨零。它不是全研发搜索校正、独立OOS或未来盈利概率；gross不同的美股三因子没有因此获得统计有效性声明。

原美股三因子40.08%／23.45%历史参考及其不确定性记录保持原样，未按本批新日内共同资格重跑，不当成本批严格同资格对照或新盈利发现。

## 数据与核验

同日名义开收盘比值与供应商单位比值最大误差6.66e-16；重建OHLC与冻结执行报价最大相对误差4.44e-16。美股7,652个缺失／无效OHLC单元保持UNKNOWN，不归零、不向前填开盘、不按收益削尾；港股该项为0。共同资格日均中位美股487只、港股10只。新因子与总动量Rank相关均值约0.759／0.539，未触发0.99同义停止条件。向量公式独立核对误差不超过3.89e-14，未来扰动不改变过去分数。

主批次核对{v['equity_rows']:,}行净值、{v['fills']:,}笔成交、{v['target_cells']:,}个目标单元；支持性对照另核对{av['equity_rows']:,}行、{av['fills']:,}笔、{av['target_cells']:,}个目标单元。最大NAV／现金误差均低于1e-10。主库32 bench／35登记、支持库8 bench／11登记，全部disabled；原失败、工具回执、原始输入和账本保留。

主批次16组gross／zero配对中14组的六个财务文件逐字节相同，只有美股三因子两种成本存在上述应收估值差异。初次测试因合成全库输入缺open字段而失败，记录保留；补齐测试输入后17项通过，未削弱因子的缺失检查。

日内单位因子抵消不等于真实开盘竞价／历史修订已认证。美股总回报特征沿用冻结源，港股因果分红特征仍依赖发行人日期、税率、FX与到账假设；两市场固定队列、身份／退市、历史发布版本及券商托管未知仍保留。港美股总目标未完成，后续应先核对已知现金金额与未知到账时钟的原生契约，再评价扩展，不能用零估值的条件损失或gross估值的条件收益当成已兑现事实。

[冻结协议](protocol.json) · [108项诊断](screen_summary.json) · [主账户与门槛](results.json) · [解释性区间](uncertainty.json) · [归因对照](ablation/results.json) · [验证](validation.json) · [封存](completion.json)

主批次复现使用prepare.py --batch inputs_NEW，再run_native.py --prepared inputs_NEW --batch accounts_NEW --markets US HK，不能覆盖现有目录。verify.py与支持性对照脚本目前绑定封存路径；复现需明确新只读核验目标，保留旧版来源和失败记录。
'''
    text = text.replace('gross保留HKD以外的美元已知金额估值', 'gross保留美元已知金额估值').replace('共同资格日均中位美股487只、港股10只', '共同资格的日度股票数中位数为美股487只、港股10只')
    text += '\n下一项原生会计／来源审计见[FOLLOW_UP](FOLLOW_UP.md)，不调整本批失败的信号或门槛。\n'
    (HERE / 'README.md').write_text(text)
    files = [*HERE.glob('*.py'), *[p for p in HERE.glob('*.json') if p.name != 'completion.json'],
        HERE / 'README.md', HERE / 'source_study.md', HERE / 'FOLLOW_UP.md', HERE / 'tests_final.log',
        *[p for p in (HERE / 'ablation').glob('*.py')], HERE / 'ablation/protocol.json', HERE / 'ablation/preparation.json', HERE / 'ablation/results.json',
        ROOT / 'agent/src/factors/zoo/core/equity_intraday_momentum_252_21.py', ROOT / 'agent/tests/factors/test_core_registry.py',
        ROOT / 'agent/tests/factors/test_equity_intraday_momentum.py', ROOT / 'pyproject.toml']
    save(HERE / 'completion.json', {'primary_native_accounts': 32, 'supporting_native_accounts': 8, 'actual_sqlite_bench': 40,
        'native_factor_analysis': 108, 'related_tests_passed': 17, 'historical_candidates': 0,
        'primary_decisions': result['decisions'], 'verification': v, 'supporting_verification': av,
        'source_document_pages_read': 19, 'full_manuscript_read': False, 'video_transcript_read': False,
        'broader_goal_complete': False, 'production_eligible': False, 'orders_submitted': 0, 'services_changed': 0,
        'files': {str(p): sha(p) for p in files}})
    print('REPORT_SEALED:108 diagnostics,40 native benches,0 jointly admitted candidates', flush=True)


if __name__ == '__main__': main()
