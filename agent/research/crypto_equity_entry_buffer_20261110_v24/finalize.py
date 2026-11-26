"""Freeze one rejected composition without upgrading historical or independent evidence."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,read,save,sha

assert not (HERE/'completion.json').exists()
p=read(HERE/'protocol.json');v=read(HERE/'native_validation.json');d=read(HERE/'decisions.json');rows=read(HERE/'verified_accounts.json');us=read(HERE/'us_evidence_readback.json')
assert v['attempts']==v['successes']==v['SQLite_bench_rows']==14 and v['all_artifacts_disabled'] and not d['goal_achieved']
assert len(v['financial_replication_controls'])==2 and all(all(x['identical_financial_files'].values()) for x in v['financial_replication_controls'])
for f,h in {**p['protected_hashes'],**p['source_hashes'],**p['input_hashes'],**p['source_learning']}.items(): assert sha(f)==h,f
lines=['# v24：ADX新入场与排名持有缓冲的固定组合','',
'**联合目标尚未达到，goal保持ACTIVE。** 在v23修复后的同一股息/特征合同上，本轮完成14次真实原生账户（12组合案例、2父策略复现）及14条真实SQLite bench；组合的收益与完整交易周期胜率共同改善4/12，完整campaign门槛4/12、盈利月份门槛7/12，两个跨情景联合门槛均拒绝。所有本轮应用记录disabled；没有订单、部署、运行服务修改、提交或推送。','',
'## 为什么检验这个组合','',
'复用加密策略中的趋势强度入场思想，以及已研究的入场/退出分离思想：新买入要求上一已完成交易日ADX14≥25，现有合格实际持仓豁免；新标的仅从合格topK加入，合格持仓直到排名跌出2K才允许最多一次主动替换。K=3、预算80%、固定每槽位0.8/3，缺位留现金、不加杠杆、不把AD​​X当方向信号。前一轮单独ADX和缓冲均已失败，这个叠加没有继承盈利资格。它可能减少弱趋势入场和换手，也可能延迟必要退出、增加集中与机会损失。','',
'它是一个明确的本地条件策略假设，不是原始加密策略信号或收益的复现。冻结前已看到v23所有单独机制结果，历史已反复观察；本轮没有阈值、符号、窗口或参数网格优化，也不把组合试验称为独立OOS。加密源的旧失败及其源文件hash继续保留。','',
'## 原生流程与数据合同','',
'Vibe-Trading0.1.18，先前新增的股息/特征模块属于本地扩展。使用同一已修复原生Registry特征和8次factor_analysis结果（8次稳定性门槛均失败），没有新增因子ID或重复计数因子调用。组合在已支持的SignalEngine接口实现，执行hypothesis→config/scaffold→SignalEngine→backtest→link→state/artifacts/真实SQLite bench回读；没有独立策略模拟器。','',
'冻结12个候选情景与2个实际父策略复现后才看账户结果。11个名义行情输入、176笔定时股息合约、FX严格可用时钟、4个未解决公司行动的fail-if-held、整手、T+2、TTL5、上一日成交量0.001容量、费用/滑点、0/10/20%税率情景全部不变。11个输入文件与父输入字节相同；两个父复现的6个财务文件逐一字节相同。来源付款条件、通常T+2重建的部分除息日、实际券商托管/税务身份不确定性继续保留，不因176/176来源覆盖升级为无条件全资产准入。','',
'生成的SignalEngine对11个真实标的完成历史截断和未来特征/ADX扰动前缀检查；另用父原生已成交持仓核对42个历史决策。未新增执行引擎或重复运行旧pytest：沿用v23实际63项检查与旧8次factor诊断，不能算本轮新测试/新诊断。','',
'## 费用后历史结果','',
'以下为标准费用、0税率情景、100000港币初始资金，利润单位港币，年化为日历年化。全期2021-01-04～2026-09-30；重放2024-01-02～2026-09-30。完整交易周期胜率按原生费用后交易价格损益，包含执行滑点、期末强制平仓，**不包含非交易股息现金**；股息计入账户NAV和总利润。盈利月份为另一指标，两者不互相替代。','',
'|窗口|规则|年化|绝对利润|最大回撤|完整交易周期胜率|盈利月份|','|---|---|---:|---:|---:|---:|---:|']
for window in ['full','replay']:
    for method,name in [('off','基线'),('combined','ADX25+排名缓冲'),('benchmark','2800月度目标')]:
        pool=rows if method=='combined' else p['corrected_parent_accounts']
        r=next(r for r in pool if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
        c=r['campaign_audit']['stats'];n=c['closed_campaign_count'];m=r['monthly_nav_win']
        lines.append(f"|{window}|{name}|{r['calendar_cagr']:.2%}|{r['absolute_profit']:,.2f}|{-r['max_drawdown']:.2%}|{round(n*c['net_campaign_win_rate'])}/{n} ({c['net_campaign_win_rate']:.2%})|{m['winning_months']}/{m['all_months']}|")
lines += ['','组合的7个全期、6个重放交易周期很少；两个窗口重叠且已观察，不能据此推断未来胜率。正收益不代表交易周期胜率更高，赢月更多也不能掩盖交易周期胜率下降。高税率重放情景中的收益改善也没有保持。','',
'|窗口|费用|税率|组合年化|基线年化|组合周期胜率|基线周期胜率|campaign联合门槛|月份联合门槛|','|---|---|---:|---:|---:|---:|---:|---|---|']
for c in d['cases']:
    lines.append(f"|{c['window']}|{c['cost']}|{c['tax']:.0%}|{c['candidate_cagr']:.2%}|{c['base_cagr']:.2%}|{c['candidate_campaign_win']:.2%}|{c['base_campaign_win']:.2%}|{c['campaign_status']}|{c['monthly_status']}|")
lines += ['','门槛继续要求每个窗口/费用/税率案例都具备完整证据、正利润、年化/利润高于同合同基线与2800及已重跑的已知固定子集、回撤不超过35%、至少24个月，并分别提高完整交易周期胜率或盈利月份比例。没有从结果选择获胜定义，没有抹掉之前拒绝。旧数据合同不同的所有历史前沿未全部重跑，不能宣称优于它们。','',
'![真实原生组合净值](figures/native_composition_nav.png)','',
'## 美股状态与联合目标','',
'本轮没有修改美股输入、没有新增美股回测。只读回查既有v8的16个美股原生账户（8候选+8匹配基线）：实际state.success、backtest recorded、每项真实SQLite初始bench和当前原生NAV/metrics与旧核验记录一致，未重复执行或计数。旧结果中8个配对历史情景通过campaign和月份门槛，但独立验证仍缺失。','',
'其2023-04-03～2026-09-30标准费用/gross情景（10000美元初始资金）：既有ADX新入场候选日历年化49.72%、利润30956.95美元、35/51完整交易周期盈利（68.63%）；基线41.26%、23424.51美元、35/52（67.31%）。这些是原v8历史证据，既有固定样本、行情/行动资料限制与原始因子稳定性失败不变，不称本轮新收益或独立OOS。港股尚未全情景通过，因此港美股联合目标未完成。','',
f"本轮独立核对{v['NAV_rows']:,}条实际原生NAV、{v['actual_fills']:,}笔实际成交、{v['source_clock_marks']:,}条股息时钟估值；最大NAV误差{v['max_NAV_error']:.3g}港币，最大现金误差{v['max_cash_error']:.3g}港币。实际持仓选择、前一收盘输入、整手/容量、费用/滑点、T+2冻结款、股息权利与付款释放、期末平仓和完整交易周期费用归属均核对。14个成功状态、14条真实SQLite bench及14个disabled记录逐一读回。v23的50个账户仅作父证据，本轮新运行不合并冒充64个新组合案例。",
'', '## 证据与下一步','',
'- `protocol.json`：先冻结的规则、源文件、原始失败、父原生账户与14个案例。','- `preflight.json`：真实输入的生成策略前缀/持仓检查。','- `results.json`、`verified_accounts.json`、`native_validation.json`：真实运行与核验。','- `decisions.json`：12个候选的每项门槛，4/12 campaign、7/12月份通过，整体拒绝。','- `us_evidence_readback.json`：16个既有美股原生账户的只读状态/bench核对；不是新回测。','- `runtime/accounts_v1/runs/*/`：实际配置、代码、state、artifacts及bench读回。','',
'下一步在已修复合同下重新检验此前固定的最小整手可行性与持仓缓冲对照，保持参数不变，并与当前同合同原生前沿逐项比较；若原生无法支持事件或证据不足，保留UNKNOWN而不切换模拟器。独立验证、模拟观察及实盘仍分别缺失/未授权，不能从历史收益升级。']
# Remove any invisible character accidentally copied into the identifier.
(HERE/'README.md').write_text('\n'.join(lines).replace('AD\u200b\u200bX','ADX')+'\n')
save(HERE/'next_steps.json',{'goal_status':'ACTIVE','goal_achieved':False,'next_work':'Re-evaluate prior fixed native minimum-lot feasibility and buffer combinations under corrected causal dividend contract, using unchanged parameters and matching current native controls/frontier',
    'known_source_actions_unresolved':4,'new_independent_validation':False,'orders_authorized':False,'deployment_authorized':False})
protected={**p['protected_hashes'],**p['source_hashes'],**p['input_hashes'],**p['source_learning']}
files=[f for f in HERE.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json']
evidence={str(f):sha(f) for f in files}; hashes={**protected,**evidence}
for f,h in hashes.items(): assert sha(f)==h,f
save(HERE/'completion.json',{'schema':'fixed-entry-buffer-completion.v24','completed_at_utc':datetime.now(timezone.utc).isoformat(),'phase':'PROGRESS','goal_status':'ACTIVE','goal_achieved':False,
    'new_policy_candidates':1,'native_runs':14,'actual_SQLite_benches':14,'new_factor_analysis_calls':0,'new_pytest_execution':False,'old_v23_63_passes_not_repeated':True,
    'native_NAV_rows':v['NAV_rows'],'actual_fills':v['actual_fills'],'source_clock_marks':v['source_clock_marks'],'candidate_cases':12,'paired_campaign_improvement_cases':4,'monthly_gate_pass_cases':7,
    'candidate_campaign_gate':'REJECT','candidate_monthly_gate':'REJECT','US_readbacks':16,'US_new_runs':0,'new_independent_OOS':False,'all_new_artifacts_disabled':True,
    'orders':0,'services_changed':0,'commits':0,'pushes':0,'protected_hashes':protected,'evidence_hashes':evidence,'unique_verified_files':len(hashes)})
print({'phase':'PROGRESS','goal':'ACTIVE','native_runs':14,'candidate_joint_campaign_cases':'4/12','candidate_monthly_cases':'7/12','protected_files':len(protected),'evidence_files':len(evidence),'unique_verified_files':len(hashes)})
