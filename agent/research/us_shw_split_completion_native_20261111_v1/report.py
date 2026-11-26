"""Report completed fixed-signal accounting validation and retained failures."""
from pathlib import Path
from common import HERE,read,save


def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    assert not r['primary_25_25_achieved'] and len(r['accounts'])==8
    cases={(a['cohort'],a['policy'],a['cost']):a for a in r['accounts']}
    lines=['# SHW实际持仓拆股补全：连续组合未达标','',
       '**完成单一实际持仓事件补全后，固定协偏度组合2021—2026连续账户年化17.73%、最大回撤27.07%，未达年化≥25%／回撤≤25%的目标。** 这与此前2023年单独起资时段达标不同；不继续调整此候选的方向、权重或窗口。',
       '', '|窗口／政策|标准成本年化|最大回撤|加倍成本年化|最大回撤|','|---|---:|---:|---:|---:|']
    for c in ('early','continuous'):
        for policy in ('full','augmented'):
            a=cases[c,policy,'standard'];b=cases[c,policy,'stress']
            lines.append(f"|{c} / {policy}|{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}|{b['calendar_cagr']:.2%}|{b['max_drawdown']:.2%}|")
    lines += ['', 'early=2021-01-04至2022-12-30；continuous=2021-01-04至2026-09-30，中途没有重置资金或持仓。USD10,000起资、原2020固定股票池资格、月度Top10/dropout1/预算1、整股和原生现金结算不变。full为原三因子，augmented为原先冻结的75%原评分百分位＋25%负协偏度百分位；没有重新计算、筛选或修改评分。',
       '', '标准成本每边佣金0.3%、最低USD1、滑点0.1%；压力成本全部加倍。两者均为扣费、不含现金分红的价格收益，不是当前券商费率承诺。',
       '', '## 仅补全一项重大输入','',
       f"[发行人2021-02-03公告]({p['references'][0]})明确每一股增加两股，2021-03-23登记，3月31日收市后分配，4月1日开始拆股后交易。[SEC后续文件](https://www.sec.gov/Archives/edgar/data/89800/000119312521067572/d133201d8k.htm)也说明三比一条款。",
       '', '原始缓存SHW价格2021-03-31收盘738.01、4月1日开盘246.34，与公告的三比一价格口径一致。比例来自发行人条款，而非从价格缺口猜测。原生引擎已有整数拆股支持，因此未修改任何引擎或填充行情；只把这一个unsupported事件替换为有来源的split3事件。所有其他事件、OHLCV、信号、成本和结算日历不变。',
       '', '公告日期加两个日历日作为保守可用时间模型，早于4月1日处理时钟；它不是精确历史行情传播或券商交付认证。当前实际持仓在登记日与拆股交易日之间没有SHW订单，模型未涉及这一区间新增买方权利的推断。',
       '', '|账户|拆股前整股|模型拆股后整股|处理次数|','|---|---:|---:|---:|']
    for a in r['split_journal_checks']:
        lines.append(f"|{a['key']}|{a['prior_whole_shares']:.0f}|{a['modeled_post_split_shares']:.0f}|1|")
    lines += ['', '4个持仓账户都在2021-04-01处理一次三倍股数，没有碎股现金。独立逐成交／现金／NAV审计核对原生账本；4个原三因子控制账户未持有该事件股票，8类财务文件与原控制账户逐字节相同。',
       '', '4个新增组合的SignalEngine代码和data_bridge文件与此前失败账户逐字节相同；配置除新artifact标识及这一个事件外逐项一致。旧研究的4个失败账户与预测拒绝记录保持原样，没有将失败前缀当作业绩，也没有覆盖历史证据。',
       '', '## 连续组合各年实际收益','', '|年份|标准成本|加倍成本|','|---|---:|---:|']
    by={(x['year'],x['cost']):x for x in r['continuous_candidate_year_blocks']}
    for year in sorted({x['year'] for x in r['continuous_candidate_year_blocks']}):
        a=by[year,'standard'];b=by[year,'stress'];label=str(year)+('（截至9月30日）' if year==2026 else '')
        lines.append(f"|{label}|{a['total_return']:.2%}|{b['total_return']:.2%}|")
    lines += ['', '各年收益从连续账本上一交易日实际净值衔接计算，没有每年重新起资；2026年为部分年度累计收益，不作年化外推。',
       '', '8次新增原生hypothesis → config → SignalEngine → backtest → link均成功，实际读回8条initial bench；所有16个隔离研究副本禁用。9项单事件准入、重复、来源条款／时钟及原生输入适配器测试通过。36次旧因子分析按原样复用，预测门槛仍失败，没有因补全事件升格因子。',
       '', '仅留存1份实际持仓相关的发行人公告。直接HTTP留存遇403后，通过web工具提取留存并记录哈希；不是行情或分红采集。新增行情、分红请求均为0，没有批量补公司行动。源码和数据版本、输入哈希、实际run/bench、逐账户审计、事件差异及旧失败链接保存在本目录。',
       '', '限制：既有固定股票池、已观察历史、供应商修订和可用时间模型仍限制推断；无独立样本外或券商执行验证。所有结果为本地原生研究流程及既有现金账户扩展的结果，不是上游策略复制或生产批准。',
       '', '结论：该固定协偏度组合不达标，停止扩展此候选。原三因子连续标准成本仍为26.37%／27.08%，也未达回撤目标。下一步优先复核已经在较短时段达到25/25的风险预算多因子候选，明确股票池、时段和分红合同，复用缓存而不调参救回失败组合。',
       '', '证据：`protocol.json`、`source_receipt.json`、`admitted_split.json`、`results.json`、`tests.log`、各批次`per_account_audits.json`、`lifecycle_readback.json`及实际原生run artifacts。']
    (HERE/'REPORT.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'next_research.json',dict(priority='Revalidate existing risk-budget multifactor candidate under explicit matched no-dividend contract',
        source_study='equity_variance_budget_native_20261111_v1',known_valid_after_formation_window='2023-04-03 to2026-09-30',
        do_not_backdate2022_members_before_formation=True,no_new_risk_parameters=True,no_coskew_direction_or_weight_rescue=True,
        current_SHW_gap_closed=True,other_bulk_event_collection=False,preserve_all_failed_studies=True,goal_complete=False))
    print('REPORTED completed SHW accounting input;continuous17.73/-27.07;candidate rejected')


if __name__=='__main__':main()
