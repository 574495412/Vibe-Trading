"""Report fixed-candidate successes and UNKNOWN accounts without stitching them."""
from pathlib import Path
import csv
import pandas as pd
import yaml
from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');prior=read(HERE/'prior_25_25_audit.json')
    assert r['candidate_rejected'] and r['primary_25_25_status'] is None
    rows=['# 日频协偏度与原三因子组合研究','',
      '**新组合在 2023—2026 标准成本账户达到年化25%／回撤25%目标；2021年起连续账户未完成，整体目标尚不能确认。** 因子及组合的预测门槛未通过，保留拒绝结论。',
      '', '用户新目标：扣费后的连续账户日历年化至少25%，最大回撤不超过25%；加倍成本单列压力结果。协议在任何新增因子或账户结果前冻结。旧实验门槛未改写。',
      '', '| 窗口／政策 | 标准成本年化 | 最大回撤 | 加倍成本年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    for c in p['cohorts']:
        for policy in ('full','common','augmented'):
            src=r['cached_full_controls'] if policy=='full' else r['accounts']
            aa=next((a for a in src if a['cohort']==c and a['policy']==policy and a['cost']=='standard'),None)
            bb=next((a for a in src if a['cohort']==c and a['policy']==policy and a['cost']=='stress'),None)
            def cells(a):return f"{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}" if a else 'UNKNOWN|UNKNOWN'
            rows.append(f'|{c} / {policy}|{cells(aa)}|{cells(bb)}|')
    rows += ['', 'early=2021-01-04至2022-12-30，later=2023-01-03至2026-09-30；这两个窗口分别起资。continuous=2021-01-04至2026-09-30，同一账户不中途重置。各账户USD10,000、原2020固定505股资格、月度Top10、dropout1、预算1，整股、现金结算及既有非现金事件合同不变。',
      '', 'full 是已完成的原三因子缓存原生账户，没有重复计算；common 是同一评分在协偏度完整可观察池的控制；augmented 固定为75%共同池原评分百分位＋25%负协偏度百分位，通过原生 explicit combination 接口生成。两档成本、所有窗口的 common 都与原 full 的8类财务文件逐字节一致，覆盖变化没有改变实际控制账户。',
      '', '标准成本每边佣金0.3%、最低USD1、滑点0.1%；压力成本全部加倍。策略和基准沿用不含全部现金分红的价格收益口径，非当前券商报价。',
      '', '## 新因子与预测结果','',
      f"固定[OpenSourceAP CoskewACX实现]({p['references'][0]})，提交`9f053398c4995651d822e90d81526d0644c6f3e5`；[研究出处]({p['references'][1]})。每个月末使用包含该完整月份的过去12个日历月日收益，股票与市场都转为对数超额收益并去均值。",
      '', '`negative_coskew = −E[stock_centered × market_centered²] / (sqrt(E[stock_centered²]) × E[market_centered²])`。方向、窗口及75/25权重不搜索。该风险溢价假设可能增加市场极端波动暴露，并不保证防御。',
      '', '本地原生输入适配器和 Registry 因子独立实现矩代数；GPLv2参考代码只阅读定义，没有复制或执行。源允许最多5个缺失观察，本地要求完整实际XNYS窗口；市场、RF、股票缺失、非法对数域或退化方差保持未知，不沿用旧值，也不把协偏度截断到相关系数范围。固定股票池、供应商历史价格和French202609市场数据不是原CRSP多空组合复现；原源组合的12个月持有定义也不同于本地月度账户。',
      '', '|窗口|评分|次月IC|IR|正IC比例|月份数|','|---|---|---:|---:|---:|---:|']
    for a in r['predictive']:
        if a['score'] in ('raw_coskew','augmented'):
            rows.append(f"|{a['cohort']}|{a['score']}|{a['IC']:.6f}|{a['IR']:.4f}|{a['positive_ratio']:.2%}|{a['observations']}|")
    rows += ['', '原生 factor_analysis 共36次；36条IC序列和五组标签曲线独立复算一致。预测门槛为IC>0.03、IR>0.5、正IC比例>55%，要求前后两个原窗口同时通过；本因子和固定组合未通过。连续合并诊断复用同69个月份，不是新增独立样本；一年滚动估计也高度重叠。分组标签曲线是无成本预测诊断，不是可成交账户收益。',
      '', f"合计{r['independent_scalar_stock_months']:,}个股票月用标量对数变换及直接求和独立核对；扰动未来股票、市场和RF输入不会改写过去。18项时钟、窗口、缺失、退化、公式及Registry依赖测试通过。10项与原评分、三个原分量及D1的同日期百分位去重比较无abs>0.90的重复／变体。",
      '', '## 不完整账户与最小必要缺口','',
      '12次新原生尝试中8个账户成功，真实记录8条initial bench；4个新组合 early／continuous 账户在SHW.US的2021-04-01事件被原生引擎拒绝，没有bench。失败前缀收益未用于全期回报、达标或排名。已观察的SHW缓存价格由2021-03-31收盘738.01变为2021-04-01收盘249.75，配置中只有vendor factor=3、缺少法律股数权利依据的unsupported事件；不能仅凭价格比猜测合法拆股。',
      '', '按本次冻结规则，没有事后补事件或更改信号救回该实验。后续如补全，只做这一个实际持仓相关的重大拆股证据与价格口径核验，用原生事件合同另开固定信号的会计补全研究；保留本次失败和预测拒绝记录，不批量补分红或公司行动。',
      '', 'later新组合25.41%／22.64%是这个独立起资时段的标准成本结果；压力成本23.38%／23.12%，未达25%收益目标。它不证明2021年起连续账户达标。',
      '', '## 新目标下的旧账户核对','',
      f"对已有前沿审计限定的20项研究／407个原生账户按新目标作事后筛选，73个匹配引用归为26条不同财务路径；逐一读回真实SQLite bench并用实际净值复算。其中2条使用事后股票池回溯到成分确定前，不能作为有效达标证据。其余主要是2023或2024开始的较短美股窗口，包含旧分红合同、ETF及不同股票池；不与当前2021起不含分红合同混排，也不计作独立验证。见`prior_25_25_audit.json`。",
      '', '这说明已有条件化短窗口达标候选值得优先复核，不能说项目没有任何历史达标结果；也不能把这些不同合同的数字当作同一策略的完整连续业绩。',
      '', '全部24个隔离研究副本已通过原生SDM禁用，新增组合假设记为rejected，控制假设保留历史参考。没有订单、部署或运行服务变更。',
      '', '新增行情、分红、公司行动请求均为0；仅固定抓取1份GitHub定义源码，其余来源、价格及市场数据复用缓存。',
      '', '证据：`protocol.json`、`sources.json`、`deduplication.json`、`results.json`、`tests.log`、`prior_25_25_audit.json`，以及各隔离批次的实际tool receipts、state、bench、逐账户审计和失败记录。',
      '', '结论：不升格协偏度因子或组合，不反转方向／调权救回。保留已有原三因子连续参考，优先补全实际持有SHW的重大输入缺口，并审计已达标短窗口候选在统一合同下的稳定性；总体目标仍在研究。']
    (HERE/'REPORT.md').write_text('\n'.join(rows)+'\n')
    item=read(HERE/'runtime/inputs_early/prepared.json')['markets']['US']
    source=next(s for s in yaml.safe_load(Path(item['bridge']).read_text())['sources'] if s['symbol']=='SHW.US')
    data=pd.read_csv(source['path'],index_col=0)
    cfg=read(item['base_config'])
    save(HERE/'next_research.json',dict(priority='Minimal held-SHW split input completion,not bulk corporate-action collection',
        symbol='SHW.US',event_date='2021-04-01',raw_source=source['path'],source_sha256=sha(source['path']),
        observed_prices=data.loc['2021-03-29':'2021-04-06',['open','close']].reset_index().to_dict('records'),
        existing_event=[e for e in cfg['us_corporate_actions'] if e['symbol']=='SHW.US'],
        required_evidence='Original company split terms and publication timing;verify raw price units;use supported native split event only if proven',
        no_ratio_guessed_from_price=True,preserve_current_failures_and_predictive_rejection=True,no_signal_or_weight_changes=True,
        alternative_priority='Revalidate existing shorter-window25/25 candidates under explicit matched contracts,using cached events only',
        no_bulk_dividend_or_event_backfill=True,goal_complete=False))
    save(HERE/'factor_classification.json',dict(registry_id='core_equity_neg_coskewness_12m',stage='research',implementation_tests_passed=18,
        predictive_gate=False,shorter_window_standard_target=True,shorter_window_stress_target=False,
        full_continuous_target=None,incomplete_economic_evidence=True,candidate_rejected=True,production_eligible=False))
    print('REPORTED shorter-window25/25success;continuousUNKNOWN;predictive rejection retained')


if __name__=='__main__':main()
