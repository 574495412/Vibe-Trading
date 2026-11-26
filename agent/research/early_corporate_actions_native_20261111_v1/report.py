"""Seal early source-intake progress without counting failed prefixes as returns."""
from collections import defaultdict
from pathlib import Path
import ast
from common import HERE, ROOT, read, save, sha

def main():
    batches=[read(HERE/'runtime'/b/'verified.json') for b in ['accounts_v1','accounts_v2','accounts_v3']]
    initial=read(HERE/'catalog_summary.json')
    before=read(HERE/'runtime/inputs_v1/US/base_config.json')
    after=read(HERE/'runtime/inputs_v3/base_config.json')
    staged=read(HERE/'runtime/inputs_v4/base_config.json')
    units=read(HERE/'unit_review.json')
    remaining=[e for e in after['us_corporate_actions'] if e['kind']=='unsupported' and 'EARLY_CASH' in e.get('reason','')]
    price_gaps=[e for e in after['us_corporate_actions'] if e['kind']=='unsupported' and 'PRICE_ADJUSTMENT' in e.get('reason','')]
    primary=read(HERE/'verified_event_amendments_v2.json')['events']+read(HERE/'verified_event_amendments_v3.json')['events']
    assert len(primary)==len({(e['symbol'],e['date']) for e in primary})==20
    for event in primary:
        assert sha(event['source_file'])==event['source_sha256']
    latest=batches[-1]
    by_policy=defaultdict(set)
    for row in latest['failed_accounts']:
        by_policy[row['policy']].add(row['failure_reason'])
    staged_cash=[e for e in staged['us_corporate_actions'] if e['kind']=='unsupported' and 'EARLY_CASH' in e.get('reason','')]
    gaps={'native_latest_blockers_on_inputs_v3':{p:sorted(v) for p,v in by_policy.items()},'cash_events_remaining_on_inputs_v3':len(remaining),'staged_inputs_v4_cash_events_unresolved':len(staged_cash),'staged_inputs_v4_native_run_completed':False,'cash_unit_candidates_withheld':units['cash_candidate_rows_withheld'],'price_adjustment_events_remaining':len(price_gaps),'next_priority':'Resolve MRO cash notices, BBWI historical issuer/ex-date/payment evidence and withheld cash units, then run staged inputs_v4; do not carry old v3 blocker dates as proof v4 has passed earlier events. Preserve all native sources and previous failure records. Price factors must not be treated as legal shares.','early_candidate_returns':'UNKNOWN'}
    save(HERE/'NEXT_DATA_GAPS.json',gaps)
    summary={'native_attempts':sum(b['attempts'] for b in batches),'completed_SPY_accounts':sum(len(b['completed_accounts']) for b in batches),'failed_candidate_accounts':sum(len(b['failed_accounts']) for b in batches),'actual_SQLite_benches':sum(b['actual_benches'] for b in batches),'disabled_artifacts':sum(b['disabled_artifacts'] for b in batches),'primary_events_added_or_upgraded':len(primary),'cash_gaps_resolved':initial['unresolved_cash_rows']-len(remaining),'cash_gaps_remaining':len(remaining),'price_adjustment_gaps_remaining':len(price_gaps),'factor_analysis_calls':18,'candidate_returns':'UNKNOWN','completed_early_strategy_research':False,'independent_oos':False,'production_eligible':False,'broader_goal_complete':False,'orders_submitted':0,'services_changed':0}
    save(HERE/'summary.json',summary)
    summary.update(staged_inputs='inputs_v4',staged_inputs_native_run_completed=False,cash_unit_candidates_withheld=units['cash_candidate_rows_withheld'],staged_cash_gaps_remaining=len(staged_cash))
    save(HERE/'summary.json',summary)
    failures=[]
    for batch in batches:
        reasons={}
        for row in batch['failed_accounts']:
            reasons[row['policy']]=row['failure_reason'].split('UNRESOLVED_MATERIAL_ACTION:')[-1]
        failures.append('|'+batch['batch']+'|'+'|'.join(reasons.get(p,'—') for p in ['combined','momentum','acceleration'])+'|')
    tests=(HERE/'tests.log').read_text().strip().splitlines()[-1]
    text=f'''# 早期公司行动输入与原生扩窗：研究仍未完成

本轮恢复2021–2022年源数据并启动原三因子、动量、价格臂及SPY的原生扩窗。**三批48次原生尝试中，只有12个SPY对照完成并写入bench；36个策略账户因实际持仓事件缺失中止。策略收益仍为 UNKNOWN。** 不能把未完成前缀当作收益、回撤、经济失败或盈利证据，也不能据SPY完成宣称三因子扩窗完成。

## 实际数据补充

冻结源含完整早期价格、成交量、现金分派和价格调整字段。原始503标签样本有3,140笔现金行及30个非平凡调整；保持原495股研究队列后为 **3,108笔现金行、28个调整**，未引入被隔离的其他标签。

从原先封存的Nasdaq和StockAnalysis记录初步拼接 **1,873个条件现金候选输入**，不是1,873个已完成单位／时钟认证的事件。Nasdaq按原已有未缩放现金研究合同；StockAnalysis沿用原已有整数正向拆股现金单位模型。GE／WRB／RJF起初不走该后备恢复；后续单位审核又撤回 **{units['cash_candidate_rows_withheld']}项**存在未来反向、分数或复合调整疑问的现金候选。付款日未知仍锁定；未抓到事件不写成零。所有28个早期股权调整在缺法律条款时均为原生unsupported，持有时失败。

定点取得原始[ALB公司公告](https://www.nasdaq.com/press-release/albemarle-corporation-announces-dividend-2021-02-25)、[FedEx发行人历史表](https://investors.fedex.com/stock-information/dividends/default.aspx)、PWR的四份当年公告，以及[FCX发行人历史表](https://investors.fcx.com/investors/stock-and-dividend-information/dividend-history/default.aspx)和2021-03-24首份公告。确认或升级 **20条事件合同**，其中 **10条关闭原先现金缺口**，其余升级已有二级来源。源HTML、提取文本、URL与SHA保存在runtime/targeted_sources_v1及v2。

ALB首笔0.39美元、FDX的八笔、PWR的四笔和FCX的七笔均逐项保留声明／发表、记录与付款日期。FCX的基础和浮动部分先分开读取，再按同一记录日与付款日合计，避免重复计息。除息日使用冻结vendor日期与发行人记录日前一XNYS会话交叉核对；不会谎称公告写了未写出的除息日期。

公告日期和声明日期分开：例如PWR的[季报](https://investors.quantaservices.com/sec-filings/all-sec-filings/content/0001050915-21-000072/pwr-20210331.htm)记载董事会2021-03-25声明，当年稿件2021-03-26发表，保守可用模型从发表日纽约日末加一小时计算。发行人历史表的声明日期仍是回溯研究假设，不是历史分发时钟认证。原生普通分红沿用现有“付款日期之后会话释放”研究合同，未声称券商真实到账、税务身份、历史网站版本或托管认证。

## 三批结果如何变化

|批次|三因子首先中止|动量首先中止|仅价格臂首先中止|
|---|---|---|---|
{chr(10).join(failures)}

后两批只替换新增来源支持的事件合同。496个输入文件（495股票及SPY）、评分、价格、24个真实月末决策、初始本金、成本、现金规则与SignalEngine不变；每批四个SPY对照的六个财务文件完全一致。三批的失败都保留，没有剔除ALB、FDX、PWR、FCX、MRO或BBWI来跑通。

当前仍有 **{len(remaining):,}条现金源缺口、{len(price_gaps)}个价格调整待法律合同确认**。这不是所有记录都将被策略持有；actual-held失败提供优先核对对象。source_priority.json只由真实未按未来标签屏蔽的月末分数作取数优先级，所有495股仍在原生输入，既不模拟收益也不推定真实持仓。

上面的现金缺口数属于已执行的inputs_v3。二次单位审核识别旧整数模型对AMCR等未来反向／复合调整不够完整，故在 **inputs_v4** 中将 {units['cash_candidate_rows_withheld']} 项候选撤回unsupported；该阶段共有 **{len(staged_cash):,}条现金待确认**，尚未运行账户。未用0.600等可能已按后来拆股调整的金额冒充原始面值，也未改写前三批的失败。旧失败时点不能证明新阶段已经通过此前时点；下一次原生运行必须使用这个更严格的阶段。

## 工作流与核验

本地Vibe-Trading0.1.18及现有原生扩展。Registry/quantlib → 18次factor_analysis（全段、2021、2022历史切片）→ hypothesis/config/SignalEngine → native backtest → link/真实SQLite bench。核心因子没有换方向或权重。18次诊断保留初始未知行动的标签屏蔽，后续来源修复未借机改标签挑分数；屏蔽后的无费用分组不是账户收益。

每个完成账户由独立脚本核对实际成交、费用、整股、结算、现金、NAV和目标；失败账户核对state=failed、bench=skipped且数据库没有bench，不填写收益。全部 **{summary['disabled_artifacts']}个登记禁用**；相关测试 **{tests}**。原生周边模块未新增账户模拟器；辅助脚本仅作源输入、准备和审计。

框架执行无误不代表源数据已经合格。原2022形成股票池被用于2021–2022，是带生存／形成期前视条件的回溯压力研究，不是当时可投资队列或独立样本外。此轮尚不能确认旧2023–2026三因子40.08%/37.72%历史年化能否跨周期延续。

## 后续工作与保留记录

下一步补MRO、BBWI来源及撤回的现金单位，再用inputs_v4重跑；BBWI需核实当时发行人、代码与分派单位，不能直接用当前同名页面代替。继续保留全部未知事件。合法股数、子证券、真实交付或现金单位不明的调整不会按价格因子自动准入。

首次只读金额解析遇到美元符号，准备目录未生成时的启动失败保留在native_v2_preflight_failed.log；修正解析后才创建inputs_v2。第一版Nasdaq-only目录在runtime/catalog_nasdaq_only_v1，未覆盖。三个真实批次accounts_v1/v2/v3及inputs_v1/v2/v3均保留。

本轮没有下单、部署、修改运行服务、提交或推送；更高收益／较好回撤的整体目标仍在进行，不能把这次数据整合当成已经完成策略研究。

证据：[初始源目录](catalog_summary.json)、[9条首轮确认](verified_event_amendments_v2.json)、[11条后续确认](verified_event_amendments_v3.json)、[冻结方法](protocol.json)、[诊断](screen_summary.json)、[当前摘要](summary.json)、[下一数据缺口](NEXT_DATA_GAPS.json)。真实账户、SQLite、原始来源、源码封存和分批核验在忽略的runtime/。
'''
    (HERE/'README.md').write_text(text)
    for p in HERE.glob('*.py'):ast.parse(p.read_text())
    files=[p for p in HERE.iterdir() if p.is_file() and p.suffix in ['.py','.json','.md'] and p.name!='completion.json']
    save(HERE/'completion.json',{'scope':'Completed source-intake increment, early native strategy research still incomplete','files':{p.name:sha(p) for p in sorted(files)},'candidate_returns':'UNKNOWN','production_eligible':False,'broader_goal_complete':False,'orders_submitted':0})
    print('EARLY_REPORT',summary,flush=True)

if __name__=='__main__':
    main()
