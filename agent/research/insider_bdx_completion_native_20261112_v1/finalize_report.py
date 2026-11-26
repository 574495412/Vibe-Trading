"""Publish a negative completed replay without rewriting the original UNKNOWN."""
from pathlib import Path
from datetime import datetime,timezone
from common import HERE,ROOT,read,save,sha
r=read(HERE/'results.json');assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8
assert len(r['prior_six_complete_financial_paths_exact'])==6 and r['selected_new_candidate'] is None
by={(a['policy'],a['cost']):a for a in r['accounts']};rows=[]
for key,label in [('baseline','原组合基准'),('pattern_source','非例行买入者直接策略'),('all_buyers','全部已分类买入者对照'),('blend','固定75/25组合')]:
 a=by[key,'standard'];b=by[key,'stress'];rows.append(f"|{label}|{a['calendar_cagr']:.2%}|{abs(a['max_drawdown']):.2%}|{b['calendar_cagr']:.2%}|{abs(b['max_drawdown']):.2%}|")
text='''# BDX原生权益补齐后的内部人模式策略回测

本轮完成单项必要的原生接口扩展，再按上一轮冻结的分数和账户参数回测。8个完整原生账户和8条实际SQLite initial bench均完成。非例行买入者直接策略标准扣费日历年化为-3.90%，不满足50%/25%目标；原始预测失败仍成立。此结果属于新批次，上一轮两个因BDX中断的UNKNOWN没有被覆盖或改成成功。

## 同口径完整账户

固定2022美股495证券，资金USD10000，2023-04-03至2026-09-30，月度Top10/dropout1、原adaptive预算、无杠杆、整股、既有现金交收规则，排除全部现金分红。标准成本30bp佣金/最低USD1，加10bp滑点；压力成本全部加倍。未知现金应收沿用zero场景，既不是已确认现金收入，也不能用于买入。

|方案|标准净年化|最大回撤|压力净年化|最大回撤|
|---|---:|---:|---:|---:|
'''+ '\n'.join(rows)+'''

两份原基准和四份上一轮已完成的对照/组合，共6个账户的净值、仓位权重、目标、实际成交、现金及权益日志逐值精确一致。这支持本轮对默认路径和既有结果的回归检查；不夸大为所有市场/服务的验证。全部9个隔离研究克隆通过原生SDM禁用。无订单、部署或运行服务变更。

## 单项原生扩展及原始依据

[BD原始SEC8-K](https://www.sec.gov/Archives/edgar/data/10795/000119312526042827/d104936d8k.htm)说明2026-02-09完成分拆及后续合并，BD母股保留，每股先分配1股SpinCo再按0.135343148384084换成WAT。[原始SEC索引](https://www.sec.gov/Archives/edgar/data/10795/000119312526042827/0001193125-26-042827-index.html)与UTC submissions同时确认接受时间为2026-02-09纽约16:18:11，早于2026-02-10开盘。不会使用新闻稿近似的0.135替代确切比例。

[BD的登记日及due-bill公告](https://d1io3yog0oux5.cloudfront.net/_f93a7190cb6900995fce2a9b01ac0b4e/bd/news/2026-01-27_BD_Announces_Record_Date_for_the_Spin_Off_of_its_932.pdf)说明登记日为Feb5，但普通股从Feb5至完成日携带可转移权益，之后首个交易日除权。因此该明确模型按Feb9收盘前的持股计权益，不能只冻结Feb5快照。公告仅有日期，按纽约当日EOD+1h建模为可用；这并不认证历史首次可见。当前SECmetadata也不等于当年数据商的实际到达时间。

[同一原始8-K的新闻稿附件](https://www.sec.gov/Archives/edgar/data/10795/000119312526042827/d104936dex991.htm)说明零碎股支付现金，但实际金额及到账日期未验证。母公司收到的40亿美元不是股东可支配现金。6份原始文档/metadata均直接抓取成功并保留SHA；正文、比例、完成状态和时钟在输入准备阶段核对。

本地原生owner为`backtest.engines.stock_distribution_cil`，经`USCashAccountMixin`的显式`us_stock_distribution_cil_contract=true`事件接入；kind保持distribution，母股保留，不套用会删除母股的merger路径。复用原生精确有理数整股分配算术，独立验证分配/due-bill/时钟契约。整数子股在除权日模拟交付，下一交易日按原生现金执行层出售；未确认的零碎现金留作不可用权益，不创建分数股成交或猜测付款日。该整股交付模型不是券商托管认证。母股成本保留、增量子股账面成本0是研究记账约定，不是税务成本分摊。

默认False/缺省及旧合并路径保持原有接口行为。BaseEngine部分减仓新增可选reason参数，默认仍为target_rebalance；新分配子股的部分卖出能如实标为modeled_delivered_share_sale并保留原有子股仓位。重复权益、非整股母股、缺失/无效报价、重叠交付日期、晚时钟及错误账户模式均拒绝。持仓出错会终止研究回测，未实现实盘重启/托管账本。

## 实际回放边界与检验

503份原始报价/分数输入逐字节相同，采用硬链接保留；预算、42次决策/执行日、因子方向、权重、股票有限输入掩码和资金/费用均未改动。只将BDX2026-02-10的price-only unsupported事件替换成有来源的股票分配。母股不再被当作终止证券，这是契约修复；6份已完成对照的实际路径仍全部精确一致。

93项针对性测试通过，包括现有合并/SEC时钟路径，以及新增的母股保留、登记日后买入的due-bill权益、除权前卖出和除权当日买入的不享有权益、精确零碎权益、整数子股成交/交收、已有子股仓位的部分减仓、重复记账和未知款项不可用。

两份真实原生回放在除权前分别持有5股/4股BDX；它们分别对应0.67671574192042及0.541372593536336股WAT权益，**整数子股均为0**。本轮实际账户没有新增WAT整股成交；有正整数交付和已有子股的卖出分支由上述原生测试验证。两笔零碎权益按既有zero场景记为0、不可支用、付款未知。因此完整账户收益是明确假设下的研究结果，不是已核实的实际全额分配现金回报。

原生positions.csv记录NAV权重而非股数。权益股数从实际除权前成交推导，再用仓位权重×净值÷收盘价反核。最初的单位校验错误及Python导入作用域错误均保留；只修正了核验脚本，金融批次仅运行一次。准备阶段的NBSP文本归一化和历史源版本查找错误，以及测试夹具漏掉保留母股报价的失败记录也保留，不通过放宽原生检查修复。

## 因子与后续结论

不新增Registry定义或factor_analysis调用；复用上一轮15组唯一诊断。原始非例行数量IC0.000266、IR0.0045的失败不因账户完成而改变。源策略、对照与固定组合均不达50%年化目标，不调整符号、窗口、权重、成本或股票池来补救。Registry仍72项，其中research63项。所有历史已观察，无独立OOS、纸盘或实盘结果。

旧研究目录及2个UNKNOWN原封保留，原生实现的旧版本另存并按原hash引用。本轮将该策略的完整经济结果从未完成补齐为新批次的负面证据；50%年化/25%回撤总目标仍active。

证据：[admitted_event.json](admitted_event.json)、[input_admission_verification.json](input_admission_verification.json)、[results.json](results.json)、[milestones.json](milestones.json)、[evidence_manifest.json](evidence_manifest.json)。
'''
(HERE/'README.md').write_text(text)
save(HERE/'validation_corrections.json',dict(financial_batch_runs=1,no_strategy_signal_or_financial_parameter_change=True,
 preserved_failures=['tests_initial.log','prepare_initial_whitespace_failure.log','prepare_initial_version_lookup_failure.log','evaluate_initial_position_units_failure.log','evaluate_initial_import_scope_failure.log'],
 corrected_checks=['Retained mother needs its own valid quote;fixture now supplies it','Normalize NBSPsource whitespace without rewriting source bytes','Resolve exact source hash to a retained version,not a changed owner path','Infer shares from actual fills and reconcile NAVweights;positions.csv is not share quantity','Remove later localjsonimport shadowing the earlier report computation'],evaluation_source_sha256=sha(HERE/'evaluate.py'),final_evaluation_log_sha256=sha(HERE/'evaluate_final.log')))
m=dict(checkpoint='NATIVE_PARENT_RETAINING_STOCK_DISTRIBUTION_AND_FULL_UNCHANGED_REPLAY',native_extension='agent/backtest/engines/stock_distribution_cil.py',tests_passed=93,new_native_accounts=8,new_actual_initial_benches=8,prior_complete_financial_paths_exact=6,newly_completed_source_accounts=2,old_UNKNOWN_preserved=2,native_source_integer_children_delivered=0,native_fractional_cash_payments_created=0,fractional_proceeds_and_custody_unverified=True,new_registry_definitions=0,new_factor_analysis_calls=0,reused_unique_factor_diagnostic_sets=15,old_predictive_rejection_retained=True,all_completed_candidates_failed_50_25=True,isolated_artifacts_disabled=9,goal_complete=False,production_eligible=False,new_market_requests=0,new_dividend_requests=0,orders_submitted=0,services_changed=0)
save(HERE/'milestones.json',m)
save(HERE.parent/'multifactor_50_rd_20261111_v1/progress_insider_bdx_completion_20261112.json',dict(status='ACTIVE_TARGET_NOT_REACHED',study=str(HERE),milestones_sha256=sha(HERE/'milestones.json'),standard_source_calendar_cagr=by['pattern_source','standard']['calendar_cagr'],standard_source_drawdown=by['pattern_source','standard']['max_drawdown'],old_6_paths_exact=True,original_factor_rejected=True,no_parameter_rescue=True,old_UNKNOWN_not_rewritten=True))
print('REPORTED_COMPLETED_NATIVE_NEGATIVE_SOURCE',flush=True)
