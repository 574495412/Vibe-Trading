"""Report frozen endpoint contrast without recasting historical success as OOS."""
from pathlib import Path
import ast
from common import HERE, ROOT, read, save, sha

def main():
    result = read(HERE / 'results.json')
    source = read(HERE / 'source_readback.json')
    clocks = read(HERE / 'event_input_validation.json')
    window = read(HERE / 'window_contract_audit.json')
    assert source['targeted_definition_found'] and not source['targeted_truncated']
    assert clocks['selected_cells_independently_rebuilt'] == window['post_manifest']['chosen']
    rows = []
    for policy, title in [('legacy_combined','旧窗口三因子'),('post_combined','四个披露后收盘三因子'),('acceleration','仅价格臂'),('benchmark','SPY')]:
        entries = []
        for cost in ['standard','stress']:
            gross = next(r for r in result['accounts'] if r['policy']==policy and r['cost']==cost and r['claim']=='gross')
            zero = next(r for r in result['accounts'] if r['policy']==policy and r['cost']==cost and r['claim']=='zero')
            assert abs(gross['calendar_cagr']-zero['calendar_cagr'])<1e-12 and abs(gross['max_drawdown']-zero['max_drawdown'])<1e-12
            entries += [f"{gross['calendar_cagr']*100:.2f}%", f"{abs(gross['max_drawdown'])*100:.2f}%"]
        rows.append('|'+title+'|'+'|'.join(entries)+'|')
    tests = (HERE / 'tests.log').read_text().strip().splitlines()[-1]
    text = f'''# 申报反应窗口校准：同样三段收益，不同的信息区间

本轮完成 **{result['attempts']} 个原生账户、{result['actual_SQLite_benches']} 条实际 SQLite bench**。纯披露后窗口组合未通过冻结的经济与全池预测门槛；旧组合的较强历史结果保持，但应准确称为申报时钟附近的反应代理，不能称为四个披露后收盘的收益。

|同账户口径|标准净 CAGR|标准最大回撤幅度|压力净 CAGR|压力最大回撤幅度|
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

日期 2023-04-03 至 2026-09-30；USD10,000、固定 2022 队列 495 股、42 个原月末决策、下一交易日开盘、前十等权、按真实持仓每月最多主动换一只。价格臂固定为 2/3 动量百分位＋1/3 加速百分位；三因子为价格臂和事件百分位各半，缺事件回退完整价格臂。

标准单边佣金 30bp／最低 USD1、滑点10bp，压力翻倍；整股、现金结算及公司行动沿用原生合同。每种策略两档费用、两档未知日期应收估值，共四情景，所有毛额／零估值路径的收益和回撤相同。它们仍是研究合同，非券商真实入账、税务或容量认证。

## 来源定义与实际实现

[Novy-Marx 的论文](https://www.nber.org/system/files/working_papers/w20984/w20984.pdf)使用 Compustat 的公告日期，CAR3 覆盖公告前一交易日至后一交易日。原生 read_document 对封存 PDF 的第4–6页做了定点重读，3页、未截断、无需OCR，定义实际出现在返回正文；原来的1–10页回执有截断，未把它说成完整十页或44页全文阅读。

本地旧实现使用 SEC Item2.02 受理时间＋一小时作可用时钟，取第一个严格晚于它的收盘为 c0，窗口为 c[-2]、c[-1]、c0、c1，共三个收盘到收盘区间。全部 **{window['legacy_manifest_cells']:,} 个股票月**均为两次可用前、两次可用后收盘。所有结束点仍不晚于月末决策，发现这个定义差异不等于证明未来函数。

新假设通过本地原生 admitted_filing_windows 取四个不早于可用时钟的收盘，仍是三个区间，但时段完全不同。它不是旧信号的同义改名，也不是论文原始 CAR3。SEC 的受理时钟不等于首发业绩公告时间；报告期、申报日或法定事件日均未用来回填首发时钟。本地的股票端点总回报减 SPY 端点总回报，也不等于复现原论文股票池和逐日异常收益构造。

共享因子 Registry 仍使用通用端点差公式 core_filing_response_excess_return，没有重复注册一份相同公式冒充新因子。新 SEC 输入适配器属于本地扩展，复用已有本地原生窗口模块；Qlib 只提供固定 TopkDropout 思路参考，不称这是 Qlib 或论文的完整复现。

## 预测诊断与账户结果

21 次 Registry／factor_analysis 全段、形成段、历史回放段诊断保留原始输入、IC 与分组曲线。全段旧事件分量 IC/IR 为 0.019937/0.2419，新事件为 0.023360/0.3278；旧三因子为 0.021195/0.1526，新三因子为 0.023885/0.1906。新三因子未达到 IC>0.03 且 IR>0.5 的原门槛。

新事件分量在2025年后的历史回放中 IC/IR 为0.038668/0.7736，但全期较弱；该区间已经被观察，不能单挑它认定准入。更高的部分预测指标没有带来更好的集中账户收益。四个新三因子情景都落后于旧三因子和仅价格臂，未按结果再改天数、方向、权重、缺失回退或选股。

## 原生与独立验证

本地包0.1.18加已有原生扩展。主要链为 Registry/quantlib → factor_analysis → hypothesis/config → SignalEngine → native backtest → link → 实际 bench；独立脚本只审计实际原生结果，不生成替代账户。

从 **{clocks['source_files']} 份认证封存输入**解析 **{clocks['raw_item202_records_by_CIK']:,} 条 Item2.02 记录**，独立核对时钟、完整四个收盘、90日、最新已完成事件及 BLK/XOM 主体衔接，重建新窗口 **{clocks['selected_cells_independently_rebuilt']:,} 个股票月**。这不是 SEC 历史修订版本完整性认证。原生窗口模块只更正文档中的旧美股等价表述，去除文档后的 AST 与扩展前完全一致，前版原字节已归档。

独立核验 **{result['NAV_rows_audited']:,} 行NAV、{result['fills_audited']:,} 笔成交、{result['target_cells_audited']:,} 个目标单元**；最大 NAV／现金误差 {result['max_NAV_error']:.3g}／{result['max_cash_error']:.3g} USD。12个原对照账户各六个财务文件与此前原生结果逐字节一致，未来价格扰动不改变此前评分。相关测试 **{tests}**。登记的 {result['disabled_artifacts']} 个策略／因子全部 disabled，假说保留探索状态，不启动模拟盘或实盘。

## 后续边界

这是对已观察历史和已选择强组合的定义校准，不是独立样本外或新的盈利发现。当前证据保留旧历史参考，拒绝以本轮纯披露后窗口替换它。

原计划向2021–2022扩窗：总回报和名义OHLC确有早期数据，但现有原生公司行动合约只覆盖2023年以后。早期分红、拆合股、分拆／终止等尚未按同一原生合同补齐，不能直接把价格面板当完整可交易账户。这个缺口继续保留，未使用替代账户模拟器。

固定队列、生存条件、数据版本、申报首发时间、真实现金到账、独立验证和历史试验选择偏差仍未解决。前向观察文件、运行服务与发布开关未改变；本轮没有下单、部署、提交或推送。

证据：[冻结协议](protocol.json)、[窗口定义核查](window_contract_audit.json)、[论文读回](source_readback.json)、[原始申报独立核验](event_input_validation.json)、[预测诊断](screen_summary.json)、[账户与晋级判定](results.json)。实际来源字节、工具回执、SQLite、原生run_dir和财务文件在忽略的runtime/。
'''
    (HERE / 'README.md').write_text(text)
    for p in HERE.glob('*.py'):
        ast.parse(p.read_text())
    files = [p for p in HERE.iterdir() if p.is_file() and p.suffix in {'.py','.json','.md'} and p.name!='completion.json']
    save(HERE / 'completion.json', {'scope':'Completed frozen event-window contrast; broader high-return low-drawdown objective remains active', 'files':{p.name:sha(p) for p in sorted(files)},'independent_oos':False,'production_eligible':False,'broader_goal_complete':False,'orders_submitted':0,'services_changed':0})
    print('REPORT_SEALED',len(files),flush=True)

if __name__ == '__main__':
    main()
