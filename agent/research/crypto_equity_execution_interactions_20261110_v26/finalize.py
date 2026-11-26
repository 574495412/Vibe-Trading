"""Freeze complete fixed-interaction evidence and the next source-supported hypothesis."""
from datetime import datetime,timezone
from common import HERE,read,save,sha
assert not (HERE/'completion.json').exists()
p=read(HERE/'protocol.json');v=read(HERE/'native_validation.json');ctx=read(HERE/'feasibility_context_validation.json');d=read(HERE/'decisions.json');rows=read(HERE/'verified_accounts.json');diag=read(HERE/'exit_rank_diagnostic.json')
assert v['attempts']==v['successes']==v['SQLite_bench_rows']==26 and v['all_artifacts_disabled']
assert ctx['successful_candidate_audits']==24 and ctx['max_open_equity_error']<1e-6 and d['full_matrix_complete']
assert all(g['campaign_gate']=='REJECT_KNOWN_NECESSARY_GATE' and g['monthly_gate']=='REJECT_KNOWN_NECESSARY_GATE' for g in d['entire_fixed_family'])
for f,h in {**p['protected_hashes'],**p['source_hashes'],**p['input_hashes'],**p['source_learning']}.items():assert sha(f)==h,f
lines=['# v26：三个固定执行机制的完整交互检验','',
'**港美股更高年化、绝对利润和胜率的联合目标仍未达到，goal保持ACTIVE。** 本轮26次真实原生运行（24个新组合情景、2个父账户复现）及26条真实SQLite bench全部完成。修正股息合同后的三个二元机制现已组成8种固定核心规则：96个唯一核心账户、12个唯一2800基准账户；按原先交易价格周期胜率和盈利月份两套独立门槛，没有核心候选通过全部窗口/费用/税率条件。没有订单、部署、运行服务修改、提交或推送。','',
'## 规则、来源与原生所有权','',
'固定三轴：ADX14≥25仅约束新入场，原生最小整手开盘计划过滤无法入场的新名字，合格持仓退出排名采用2K缓冲。原规则合格实际已持仓豁免入场过滤；K=3、80%预算、固定每槽位0.8/3、月度最多一次主动替换、缺位留现金；不改变阈值、方向、回看期、预算或按窗口切换策略。','',
'本轮只补齐此前未检验的ADX＋可行性、ADX＋可行性＋缓冲两格，之前6个固定核心规则和2800保留作同合同对照。此前结果已见、历史已反复观察，不能把完整矩阵当新独立样本或参数搜索的无偏胜者。','',
'Vibe-Trading0.1.18，使用同一修正因果股息特征、原生Registry及先前8次factor_analysis（稳定性门槛全部失败）。组合经支持的SignalEngine接口，实际执行hypothesis/config/scaffold→SignalEngine→backtest/link→state/artifacts/真实SQLite回读；没有新增引擎、因子、因子调用、pytest运行或独立账户模拟器。相关ADX、EntryFeasibilityMixin、TimedDividends与特征模块是本地扩展，不称上游已有功能。','',
'加密源保留趋势强度新入场、最小金额拒绝不消耗槽位、进入/退出分离的原代码与旧失败。股票整手规则是本地改写，不继承加密收益资格。11个标的名义OHLCV输入字节不变，176笔定时股息、FX严格信息时钟、4个未解决行动的fail-if-held、费用/滑点、上一日成交量0.001容量、T+2、TTL5及0/10/20%显式税率情景不变。来源重建、预期付款、券商托管/实际入账、税务身份限制未升级。','',
'## 最后两种组合的费用后结果','',
'以下为标准费用、零税率情景，100000港币初始资金，利润单位港币，日历年化。全期2021-01-04～2026-09-30，重放2024-01-02～2026-09-30。周期胜率是包含执行滑点和费用的完整交易价格损益，股息计入NAV/利润但不计交易价格胜率；盈利月份独立列示。','',
'|窗口|规则|年化|绝对利润|最大回撤|完整交易周期胜率|盈利月份|','|---|---|---:|---:|---:|---:|---:|']
for window in ['full','replay']:
 for method,label in [('off','基线'),('adx_feasible','ADX＋整手可行性'),('adx_feasible_buffer','ADX＋整手可行性＋缓冲')]:
  pool=rows if method!='off' else p['corrected_parent_accounts'];r=next(r for r in pool if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
  s=r['campaign_audit']['stats'];n=s['closed_campaign_count'];m=r['monthly_nav_win']
  lines.append(f"|{window}|{label}|{r['calendar_cagr']:.2%}|{r['absolute_profit']:,.2f}|{-r['max_drawdown']:.2%}|{round(n*s['net_campaign_win_rate'])}/{n} ({s['net_campaign_win_rate']:.2%})|{m['winning_months']}/{m['all_months']}|")
lines += ['','三机制组合在标准零税重放中年化24.29%、5/5价格周期盈利，但全期年化9.02%低于基线10.13%；不能只选重放的100%胜率宣布成功。4个全期、5个重放交易周期的样本很少，两个窗口重叠、都已观察，不代表未来胜率。其他税率/费用情景也全部保留，不因某一格好看删掉。','',
'![完整固定机制族的收益与胜率](figures/native_full_family_tradeoffs.png)','',
'## 同一完整固定族的门槛回读','',
'矩阵的每一格均和同窗口/费用/税率的基线、2800、其他所有固定格比较；完整经济门槛要求正利润、严格更高日历年化/利润、回撤≤35%、至少24个月、完整交易周期证据，分别检验周期胜率和盈利月份提高。原生技能Sharpe>0.5及回撤<30%另核对。旧阶段的门槛和拒绝记录不改写，下面是加入全部固定格后的统一重评。','',
'|规则|较基线年化/利润/周期胜率共同改善|全族campaign门槛通过|全族月份门槛通过|跨全部情景|','|---|---:|---:|---:|---|']
for g in d['entire_fixed_family']:lines.append(f"|{g['method']}|{g['paired_improvement_cases']}/12|{g['campaign_pass_cases']}/12|{g['monthly_pass_cases']}/12|拒绝|")
lines += ['','提供144个原生配对机制差值（单一机制开/关、其余两个机制保持），仅作已观察历史的成分解释；没有拟合切换模型、按时期选择最佳格、重选阈值或将差值当独立试验。','',
'从v23到v26累计116次修正合同原生运行：96个唯一核心账户＋12个唯一2800账户＋8个校验对照。本轮只计新增26次；父账户只读复用不重复计数。这只是三个固定机制的研究族，不代表所有加密或股票策略都已检验。不同数据合同的旧全集未全部重跑，不能宣称其普遍优越性或无效性。','',
'## 持仓路径提供的下一项可检验解释','',
'三机制标准零税全期只形成4个完整周期，其中1299.HK从2021-01-04持有到2026-09-30，费用后交易价格损益为-1362.44港币；它没有因为失去新入场条件而自动退出。这符合原先已冻结的“过滤后排名2K退出”规则，不是回测引擎错误。','',
'实际持仓/决策进一步显示：全期61条持仓—决策观测的未过滤alpha排名已超过6，但新入场过滤后的退出排名仍≤6，其中32条还有合格未持有topK候选；重放对应14条/8条。新入场过滤会改变现有持仓的退出参照池，可能造成持仓粘滞。这些是实际持仓上的排名诊断，没有生成反事实成交、净值或收益。','',
'下一项新假设因此明确分开两条信息：新买入继续受原ADX/整手过滤；原始完整alpha池的前一收盘排名单独决定持仓是否跌出2K。阈值仍为2K、最多替换一次、实际资金与容量仍由原生引擎约束。它将作为新策略规则事前冻结和原生检验，不把旧实验追认为实现有误，也不预设其盈利。','',
'胜率口径已再次作为可选偏好向用户确认：含费用和归属股息的持仓周期总净盈利比例、原交易价格周期胜率、盈利月份比例。当前无新回复，原两套门槛保持，不能把尚未实现/核验的含股息口径替换为成功标准。加密源码的资金费收支纳入交易总收益是后续原生现金流归因的参考，尚未据此计算或宣布新胜率。','',
f"核验{v['NAV_rows']:,}条原生NAV、{v['actual_fills']:,}笔实际成交、{v['source_clock_marks']:,}条股息时钟估值，最大NAV误差{v['max_NAV_error']:.3g}港币、现金误差{v['max_cash_error']:.3g}港币。独立核对{ctx['all_native_entry_checks']:,}条实际原生开盘规划（{ctx['blocked_new_entries']:,}条新入场过滤），最大开盘权益误差{ctx['max_open_equity_error']:.3g}港币。原始排名、入场ADX、整手规划、已持有豁免、固定槽位/缺位现金、成交/费用/滑点/容量、T+2、股息权利/付款、期末平仓与完整周期费用归属均核验。26个state.success、26个ok/recorded、26个disabled及真实SQLite bench逐一回读；两个父复现各6个财务文件字节相同。",
'', '美股本轮未修改、未新增执行；先前16个真实账户回查及8个历史候选配对通过保留，独立验证缺失不变。港股研究尚未满足全情景联合改善，所以港美股目标不能完成。','',
'## 证据入口','',
'- `protocol.json`、`preflight.json`：冻结完整矩阵和2个新组合、11标的前缀及原生开盘信息边界。','- `results.json`、`verified_accounts.json`、`native_validation.json`：26次真实运行和核验。','- `family_accounts.json`、`decisions.json`：108个唯一同合同账户及所有候选门槛。','- `interaction_attribution.json`：144个已观察原生配对差值，未拟合策略。','- `observed_path_diagnostic.json`、`exit_rank_diagnostic.json`：实际持仓周期与退出排名参照池诊断，不是反事实收益。','- `feasibility_context_validation.json`：11,940条开盘权益核对。','- `runtime/accounts_v1/runs/*/`：实际配置、生成代码、state、artifacts和真实bench回读。']
(HERE/'README.md').write_text('\n'.join(lines)+'\n')
save(HERE/'next_steps.json',{'goal_status':'ACTIVE','goal_achieved':False,'next_work':'Predeclare full-alpha incumbent exit ranks separate from new-entry ADX/minimum-lot filters;unchanged2K/max1replacement/cash/fees;native supported timestamp selector only;compare all108corrected family accounts',
 'diagnostic_evidence':{'full_rank_suppression_rows':61,'full_rows_with_incoming_alternative':32,'replay_rows':14,'replay_rows_with_incoming_alternative':8},
 'user_win_metric_preference':'Optional clarification pending;original price-cycle and month gates unchanged','income_campaign_attribution':'Not implemented or evaluated;no metric substitution','unresolved_actions':4,'new_independent_validation':False,'orders_authorized':False,'deployment_authorized':False})
protected={**p['protected_hashes'],**p['source_hashes'],**p['input_hashes'],**p['source_learning']}
evidence={str(f):sha(f) for f in HERE.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'};hashes={**protected,**evidence}
for f,h in hashes.items():assert sha(f)==h,f
save(HERE/'completion.json',{'schema':'fixed-interactions-completion.v26','completed_at_utc':datetime.now(timezone.utc).isoformat(),'phase':'PROGRESS','goal_status':'ACTIVE','goal_achieved':False,
 'native_runs':26,'native_successes':26,'actual_SQLite_benches':26,'new_policy_combinations':2,'candidate_cases':24,'parent_replications':2,'unique_fixed_core_cases':96,'unique_benchmark_cases':12,'complete_fixed_family':True,
 'all_fixed_family_joint_gates':'REJECT','native_NAV_rows':v['NAV_rows'],'actual_fills':v['actual_fills'],'source_clock_marks':v['source_clock_marks'],'native_entry_checks':ctx['all_native_entry_checks'],
 'new_factor_calls':0,'new_factors':0,'new_pytest_execution':False,'US_new_runs':0,'new_independent_OOS':False,'all_new_artifacts_disabled':True,
 'orders':0,'services_changed':0,'commits':0,'pushes':0,'protected_hashes':protected,'evidence_hashes':evidence,'unique_verified_files':len(hashes)})
print({'phase':'PROGRESS','goal':'ACTIVE','native_runs':26,'unique_fixed_family_accounts':108,'protected_files':len(protected),'evidence_files':len(evidence),'unique_verified_files':len(hashes)})
