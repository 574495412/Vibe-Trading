"""Seal sourced cash-contract evidence without relabeling it as new alpha."""
from pathlib import Path
from common import HERE, ROOT, read, save, sha


def main():
    result=read(HERE/'results.json');review=read(HERE/'source_review.json')
    for path,digest in result['audit_sources'].items():assert sha(path)==digest,path
    assert len(result['accounts'])==16 and len(result['default_off_parity'])==8 and len(result['known_principal_matches_legacy_gross'])==8
    assert '119 passed' in (HERE/'tests_final.log').read_text()
    table=['| 冻结信号／会计情景 | 标准净年化 | 压力净年化 | 标准最大回撤 | 压力最大回撤 |','|---|---:|---:|---:|---:|']
    for title,policy,claim in [('三因子，旧zero','legacy_day3','zero'),('三因子，已知本金锁定','known_day3','zero'),
                               ('总动量＋低波动，旧zero','legacy_defensive2','zero'),('总动量＋低波动，已知本金锁定','known_defensive2','zero')]:
        standard,stress=[next(r for r in result['accounts'] if r['policy']==policy and r['cost']==c and r['claim']==claim) for c in ['standard','stress']]
        table.append(f"| {title} | {standard['calendar_cagr']:.2%} | {stress['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {-stress['max_drawdown']:.2%} |")
    v=result['verification']
    text=f'''# 已知现金合并本金：原生账本与来源重验证

**修复了条件现金应收的表达，没有发现新的策略收益。** 显式启用新契约后，已确认现金金额不会因支付日未知而被旧zero开关清零，但始终不能支持买入。16个原生账户全部完成；八条默认关闭路径与旧记录一致，八条已知本金路径与对应旧gross路径一致，均逐字节核对六个财务文件。原失败、gross／zero情景及旧源码保留。

## 官方来源与时钟

[CTLT完成8-K](https://www.sec.gov/Archives/edgar/data/1596783/000119312524280922/d902883d8k.htm)确认2024-12-18完成收购、每股63.50美元现金权利，并说明当日开盘前停止交易。[发行人完成公告](https://www.catalent.com/news/novo-holdings-completes-acquisition-of-catalent)亦确认金额及完成状态。它们不是该模拟账户的现金到账证明。

原生SEC索引给出的CTLT受理时间为2024-12-18T14:49:29Z，即纽约09:49，晚于开盘。沿用一小时研究可用性滞后后为15:49:29Z，**严格SEC口径不能在12月18日开盘使用该完成信息**。新接口和实际输入预检都明确拒绝此组合，未把filingDate或legalDate当成开盘前已知。

发行人当前页面JSON-LD的datePublished为2024-12-18T09:00:41Z；本批启用模型显式采用该时间加一小时，早于当日美股开盘。当前站点元数据不认证历史传播版本、实际推送或原始发布时钟，所以本批是**条件发行人时钟情景**，不据此消除PIT限制。正式8-K用于交叉核对金额和完成事实，较早可用性来自另列的发行人元数据模型。

[EA完成8-K](https://www.sec.gov/Archives/edgar/data/712515/000114036126031157/ef20079099_8k.htm)确认每股210美元、8月4日完成交易及收盘后停牌，8月5日开盘前停止交易；[Nasdaq交易所通告](https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-545)交叉确认停牌安排。原生索引受理时间2026-08-04T20:21:36Z，一小时滞后后仍早于8月5日开盘，沿用原处理日期。仍无该账户实际收款证据。

原始HTML、SEC索引、匹配accession／受理时间和SHA保存在runtime及[sources.json](sources.json)。SEC读取走原生限速客户端；没有绕过拒绝、代理轮换或调用经纪交易接口。

## 新增的原生契约

所有者为`backtest.engines.us_cash_account.USCashAccountMixin`及新增`known_cash_merger.py`。当前本地0.1.18加本地扩展，没有称为上游已认证的券商机制。`us_known_cash_merger_contract=true`默认关闭，仅支持每日US现金账户和现金-only合并，必须有正的USD金额、完成来源、独立权利ID、法律／末次交易／处理日期和带时区可用性模型；禁止子证券、或有权利、猜测付款或在已开盘之后才可用的信息。

持仓转换为已知本金应收，金额加入NAV资产，同时以无日期应收从购买力扣除；无利息、不虚构卖出、不支付佣金、不把资本释放日写成T+1／T+2。旧gross／zero开关仍管理其原有对象，新本金独立于该开关。没有确认付款，期末也保持锁定。只有有实际持仓才创建权利，重复ID拒绝、重复事件不重复入账。

`known_cash_merger_claims.json`、公司行动与现金日志同时保留数量、金额、来源、可用性模型及payment_verified=false。单位测试覆盖重复钩子、完整内存状态复制和不一致部分恢复时拒绝；**没有实现或认证实时账户的持久化重启接口**。后续若要接入已证实收款，仍需在原生所有者中扩展独立付款时钟，不能直接把本模式pay_date改成猜测值。

## 不变信号的实际账户结果

2023-04-03至2026-09-30、USD10,000、原495股票队列、相同三输入共同资格；十只目标等权、42个原始月末决策、下一交易日开盘、实际持仓最多一次主动替换、整股、结算、费用和末期处置保持不变。执行桥包含ETF／交付子证券等额外报价，不是把它们加入选股池。标准佣金30bp／最低USD1、滑点10bp，压力翻倍。年化按365.25／日历跨度，回撤含初始本金。

{chr(10).join(table)}

三因子仍是总动量、日内分量动量和低波动，支持性对照仍是原总动量＋低波动；本轮没有重算／重学权重或筛选新方向。已知本金下gross／zero得到相同路径，分别与旧gross对应。旧zero看见的条件NAV损失不再误作已知本金的基准估值，旧gross也不能解释为现金已兑现。这些方案仍低于同窗口SPY对照约20.13%／19.93%净年化，未获得原研究联合晋级。

这16个账户是会计重验证，不是16个新独立策略或新样本外；因子诊断沿用前批108项，本轮新增factor_analysis为0。仍经原生hypothesis→配置→SignalEngine→backtest→link→实际bench，三个既有因子登记只是复用定义，不替代收益账户。

## 验收与限制

119项相关测试通过，覆盖金额／模式／来源／时区、迟到时钟拒绝、重复权利、未知付款锁定、真实原生买入后合并、无法用本金买另一个股票及期末不释放本金，另有旧WBA／HK／通用现金及公司行动回归。默认关闭的八条历史控制分别匹配旧两类策略的两成本／两估值路径；开启模式的八条匹配相应旧gross。16组各六个财务文件共96项比较全部字节一致，没有为修复调整信号。

独立逐账户核对{v['equity_rows']:,}行净值、{v['fills']:,}笔成交和{v['target_cells']:,}个目标单元，最大NAV／现金误差约{v['maximum_nav_error']:.3g}／{v['maximum_cash_error']:.3g}美元。16条实际SQLite bench、19项研究登记，全部disabled；每项未支付本金和最终未释放状态单独核对。源码修改前原字节在runtime/owner_sources，原实验散列未重写，今后回放旧研究需用封存版本。

已知金额、明确来源、代码正确、条件回测净值、时点版本认证、实际账户现金和可部署策略是不同证据。本批CTLT出版时钟仍有条件性，未确认投资者税务／托管／收款，未新增独立验证；港美股较高收益／较好回撤总目标仍未完成。未下单、未部署、未改交易服务配置或既有模拟账本。

[协议](protocol.json) · [现金契约与条件时钟](known_cash_contracts.json) · [来源审计](source_review.json) · [实际账户与完整路径对照](results.json) · [封存](completion.json)

复现不能覆盖inputs_v1/accounts_v1。当前脚本绑定封存路径，重放应明确新目录并保留原字节。对付款或来源时钟有新证据时，应创建新的原生情景并核对完整财务路径，不能覆盖本批把未知改成成功。
'''
    (HERE/'README.md').write_text(text)
    files=[*HERE.glob('*.py'),*[p for p in HERE.glob('*.json') if p.name!='completion.json'],HERE/'README.md',HERE/'tests_final.log',
        ROOT/'agent/backtest/engines/known_cash_merger.py',ROOT/'agent/backtest/engines/us_cash_account.py',ROOT/'agent/tests/test_known_cash_merger.py',
        ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',ROOT/'pyproject.toml']
    save(HERE/'completion.json',{'native_accounts':16,'actual_sqlite_bench':16,'default_off_unchanged_paths':8,'known_paths_match_legacy_gross':8,
        'financial_file_comparisons':96,'related_tests_passed':119,'new_factor_analysis_calls':0,'same_signal_and_allocation':True,
        'ctlt_strict_SEC_only_open_rejected':True,'ctlt_publisher_clock_conditional':True,'broker_payment_verified':False,
        'durable_live_restart_certified':False,'verification':v,'broader_goal_complete':False,'production_eligible':False,
        'orders_submitted':0,'services_changed':0,'files':{str(p):sha(p) for p in files}})
    print('REPORT_SEALED:16 native account replays,119 tests; accounting repair only,CTLT clock remains conditional',flush=True)


if __name__=='__main__':main()
