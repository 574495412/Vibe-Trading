"""Freeze fixed-feasibility retest evidence without declaring the investment goal met."""
from datetime import datetime,timezone
from common import HERE,read,save,sha
assert not (HERE/'completion.json').exists()
p=read(HERE/'protocol.json');v=read(HERE/'native_validation.json');ctx=read(HERE/'feasibility_context_validation.json');d=read(HERE/'decisions.json');rows=read(HERE/'verified_accounts.json')
assert v['attempts']==v['successes']==v['SQLite_bench_rows']==26 and v['all_artifacts_disabled']
assert ctx['successful_candidate_audits']==24 and ctx['max_open_equity_error']<1e-6
assert all(g['campaign_gate']=='REJECT_KNOWN_NECESSARY_GATE' and g['monthly_gate']=='REJECT_KNOWN_NECESSARY_GATE' for g in d['methods'])
for f,h in {**p['protected_hashes'],**p['source_hashes'],**p['input_hashes'],**p['source_learning']}.items(): assert sha(f)==h,f
lines=['# v25：修正因果合同后的整手可行性与持有缓冲重评','',
'**目标仍未达到，goal保持ACTIVE。** 26次真实原生回测（24个既有固定规则重评、2个父账户复现）全部完成，26条真实SQLite bench逐一核验。整手可行性、整手可行性＋排名缓冲均未通过全期/重放、费用与税率情景的联合收益/胜率门槛，所有本轮应用disabled。没有订单、部署、运行服务修改、提交或推送。','',
'## 原始机制与本地原生实现','',
'重新读取Freqtrade `Wallets.validate_stake_amount` 与 `FreqtradeBot.enter_positions` 的当前源码，并逐一匹配之前冻结hash：最低交易金额无法满足可拒绝入场；拒绝不减少可用持仓槽位，可继续考虑名单中的后续候选。另保留其进入/退出分离的源码来源。没有继承加密策略的盈利证明，也没有移植其30%金额上调规则。','',
'港股使用Vibe-Trading0.1.18既有本地EntryFeasibilityMixin和原生`_plan_open_order`：以前一收盘的同一排名为依据，在实际执行日开盘按固定0.8/3槽位金额、执行开盘价/滑点及整手规划检查新入场；规划为空的未持有股票不占选择槽位，合格实际已持仓豁免。少于3个可用标的时固定每槽位权重不变，空余留现金。实际现金、T+2销售冻结、费用、上一日成交量0.001容量、TTL5重试继续约束成交。','',
'这明确使用当日可执行开盘价，不称为前一收盘已封存的整手选择。仅可行性规则继续原月度drop1；可行性＋缓冲采用合格topK新入场、合格持仓跌出2K后最多主动替换一次。K=3、80%预算、原费用/滑点、0/10/20%显式税率不变，ADX关闭。执行所有权仍在原生引擎，不使用独立账户模拟器。','',
'继续沿用v23原生Registry的因果特征及8次factor_analysis（全部稳定性联合门槛失败）；本轮没有新因子、因子调用、阈值/符号/窗口优化、引擎修改或新pytest运行。此前63项检查不计为本轮新测试。仍保留全部旧筛选/原生失败及独立验证缺失。','',
'## 数据合同与预检','',
'11个标的（10核心股票＋2800）名义OHLCV输入字节不变、176笔定时股息合约与严格可用FX时钟不变，4个未解决公司行动仍fail-if-held，来源/登记日重建/预计付款/券商托管与税务身份不确定性未升级。使用原生hypothesis/config/scaffold→SignalEngine→backtest/link→真实state/artifacts/SQLite，登记本身不算回测。','',
'在任何账户结果出现前冻结26个案例。预检时间最初写为香港2024-07-01假日，在执行预检和账户前发现并改为实际2024-07-02；旧协议及仅变更预检日的修订记录保留，财务案例/参数没有变化。两个生成策略在11标的上通过历史截断及未来特征/ADX扰动前缀一致；11个原生开盘规划确认改变当日收盘或未来报价均不改变当日计划，且确有非空规划，未产生订单。','',
'## 历史账户结果','',
'以下为标准费用、零税率情景，初始100000港币，绝对利润单位港币，日历年化。全期2021-01-04～2026-09-30，重放2024-01-02～2026-09-30。完整交易周期胜率为原生费用后价格损益、包含执行滑点及期末平仓，股息现金计入账户NAV但不计交易价格胜率；盈利月份单独报告。','',
'|窗口|规则|年化|利润|最大回撤|完整交易周期胜率|盈利月份|','|---|---|---:|---:|---:|---:|---:|']
for window in ['full','replay']:
 for method,label in [('off','基线'),('feasible','整手可行性'),('feasible_buffer','整手可行性＋缓冲')]:
  pool=rows if method!='off' else p['corrected_parent_accounts'];r=next(r for r in pool if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
  c=r['campaign_audit']['stats'];m=r['monthly_nav_win'];n=c['closed_campaign_count']
  lines.append(f"|{window}|{label}|{r['calendar_cagr']:.2%}|{r['absolute_profit']:,.2f}|{-r['max_drawdown']:.2%}|{round(n*c['net_campaign_win_rate'])}/{n} ({c['net_campaign_win_rate']:.2%})|{m['winning_months']}/{m['all_months']}|")
lines += ['','重放期更高年化并未伴随更高交易周期胜率，全期收益也未超过基线。7个缓冲交易周期样本很少；两个窗口重叠且已反复观察，不是独立OOS。不能挑重放较高收益、挑盈利月份或单一税率把失败改称成功。','',
'![原生收益与胜率取舍](figures/native_return_win_tradeoffs.png)','',
'|规则|年化/利润/周期胜率较基线共同改善|完整campaign门槛通过|完整盈利月份门槛通过|跨情景判定|','|---|---:|---:|---:|---|']
for g in d['methods']:lines.append(f"|{g['method']}|{g['paired_improvement_cases']}/12|{g['campaign_pass_cases']}/12|{g['monthly_pass_cases']}/12|拒绝|")
lines += ['','完整门槛逐项比较匹配基线、2800、已修正的60个已知原生情景及同轮另一固定规则，要求正利润、严格更高年化/利润、回撤≤35%、至少24个月、完整campaign证据，并分别严格提高周期胜率或盈利月份比例；原生技能的Sharpe>0.5、回撤<30%也单独核对。两种胜率不相互替代。额外提供“缓冲组合－可行性单独”的原生成分归因，不按归因结果改变规则。不同旧数据合同的所有历史前沿未全部重跑，不能宣称战胜旧全集。','',
f"核验{v['NAV_rows']:,}条原生NAV、{v['actual_fills']:,}笔实际成交、{v['source_clock_marks']:,}条股息时钟估值，最大NAV误差{v['max_NAV_error']:.3g}港币、最大现金误差{v['max_cash_error']:.3g}港币。进一步以已核验现金和实际成交还原入场前开盘权益，逐条核对{ctx['all_native_entry_checks']:,}条原生整手检查（其中{ctx['blocked_new_entries']:,}条新入场被过滤），最大开盘权益误差{ctx['max_open_equity_error']:.3g}港币；已持有豁免、规划数量/费用、固定槽位、实际持仓排名、整手/容量、T+2、股息权利与付款释放、期末平仓、完整交易周期费用归属均核验。26个state.success、26个ok/recorded及26个disabled记录逐一回读。",
'', '两个父复现的6个财务文件均与v23原始账户字节一致，没有修改父账户、旧结果或运行服务。美股本轮未更改、未新增执行；v24对16个既有美股原生账户的只读回查继续保留，历史8个候选配对通过仍不等于独立验证。港美股联合目标未完成。','',
'## 证据入口与下一步','',
'- `protocol.json`、`protocol_preflight_date_v1.json`、`preflight_date_amendment.json`：事前冻结及仅预检日期修订。','- `preflight.json`：真实生成策略前缀、11个原生开盘计划。','- `results.json`、`verified_accounts.json`、`native_validation.json`：26次真实运行与逐项核验。','- `feasibility_context_validation.json`：24个候选的11,940条开盘权益/可行性检查。','- `decisions.json`：每个情景的收益/胜率门槛及成分归因。','- `runtime/accounts_v1/runs/*/`：实际配置、生成代码、state、artifacts和真实bench回读。','',
'下一步只补齐三个固定二元机制（ADX新入场、整手可行性、排名持有缓冲）的尚未检验组合，先冻结，不改阈值或按窗口切换：ADX＋可行性、ADX＋可行性＋缓冲。原有6个固定核心规则和2800账户作同合同对照，完成机制交互检验而非挑单段最佳。独立验证与部署资格仍未取得。']
(HERE/'README.md').write_text('\n'.join(lines)+'\n')
save(HERE/'next_steps.json',{'goal_status':'ACTIVE','goal_achieved':False,'next_work':'Complete fixed2x2x2 mechanism interaction cells under unchanged causal contract:ADX+feasibility andADX+feasibility+buffer;compare all prior corrected native cases;no threshold or window fit',
 'unresolved_actions':4,'new_independent_validation':False,'orders_authorized':False,'deployment_authorized':False})
protected={**p['protected_hashes'],**p['source_hashes'],**p['input_hashes'],**p['source_learning']}
evidence={str(f):sha(f) for f in HERE.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
hashes={**protected,**evidence}
for f,h in hashes.items():assert sha(f)==h,f
save(HERE/'completion.json',{'schema':'causal-feasibility-completion.v25','completed_at_utc':datetime.now(timezone.utc).isoformat(),'phase':'PROGRESS','goal_status':'ACTIVE','goal_achieved':False,
 'native_runs':26,'native_successes':26,'actual_SQLite_benches':26,'candidate_retests':24,'parent_replications':2,'new_policy_candidates':0,'new_factors':0,'new_factor_analysis_calls':0,'new_pytest_execution':False,
 'native_NAV_rows':v['NAV_rows'],'actual_fills':v['actual_fills'],'source_clock_marks':v['source_clock_marks'],'native_entry_checks':ctx['all_native_entry_checks'],'both_fixed_policy_joint_gates':'REJECT',
 'US_new_runs':0,'new_independent_OOS':False,'all_new_artifacts_disabled':True,'orders':0,'services_changed':0,'commits':0,'pushes':0,'protected_hashes':protected,'evidence_hashes':evidence,'unique_verified_files':len(hashes)})
print({'phase':'PROGRESS','goal':'ACTIVE','native_runs':26,'protected_files':len(protected),'evidence_files':len(evidence),'unique_verified_files':len(hashes)})
