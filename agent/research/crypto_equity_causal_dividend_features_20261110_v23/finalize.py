"""Freeze causal-feature repair and actual native historical comparison evidence."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,ROOT,read,save,sha

assert not (HERE/'completion.json').exists()
p=read(HERE/'protocol.json'); v=read(HERE/'native_validation.json');d=read(HERE/'decisions.json'); prep=read(HERE/'features_prepared.json'); factors=read(HERE/'factor_summary.json')['diagnostics'];rows=read(HERE/'verified_accounts.json')
assert v['attempts']==v['successes']==v['SQLite_bench_rows']==50 and v['all_artifacts_disabled']
assert not d['goal_achieved'] and sum(r['predictive_power_gate'] for r in factors)==0
for file,digest in {**p['source_hashes'],**p['input_hashes'],**p['protected_hashes']}.items(): assert sha(file)==digest,file
lines=['# v23：原生因果股息特征修复与港股重跑','',
'176笔股息的来源合约已贯通原生特征与原生现金账户，但**更高年化、绝对利润和胜率的联合目标尚未达到，goal保持ACTIVE**。本轮完成50次真实原生回测和50条SQLite bench；ADX入场和持仓排名缓冲仍未通过两个观察窗口的联合门槛。没有部署、订单、服务修改、提交或推送。','',
'Vibe-Trading版本0.1.18；`backtest.dividend_features`、TimedDividends及本文策略扩展均属于本地实现，不称上游已有功能。主证据为Registry计算→factor_analysis→hypothesis/config/scaffold→SignalEngine→原生backtest→link→state/artifacts/真实SQLite回读；辅助脚本只做输入、证据核对与报告。','',
'## 特征与标签的经济含义','',
'新增原生模块复用TimedDividends，严格区分“已赚取但未到账的股息价值”和“可用于再投资的现金”。数学特征在第一个观测收盘买入分数股，之后只把已按原生时钟释放的港币现金在实际交易日开盘再投资。除息日不是交易日时，在下一实际交易日前、买入前处理旧持有份额的权利。不能用事后最终港币股息在除息日提前再投资。此特征不含费用，不是可执行账户，也不标为传统除息日再投资总回报指数。','',
'前瞻标签从观察日收盘持有一股到h个交易日后的收盘，只加持有窗口内新赚取的股息；窗口内现金不再投资，买入前已除息的应收不能继承。估值只用标签终点当时可用信息。费用、真实持仓数量、整手、T+2、资金可用性、成交容量和税率由后续原生账户负责。','',
'11个标的、2152个交易日，10只核心股票与2800基准。176笔来源合约全部接入，但来源覆盖仍带既有条件：部分除息日按历史通常T+2由登记日重建，部分付款表述为预期/约于，实际券商入账、税务身份及托管未获证明。未解决的4项公司行动（腾讯两次实物分派、中行两项供应商调整）仍未解决。','',
'不支持的公司行动默认报错。特征研究显式启用分段：当日缺失、下一可用收盘重启，完整252日动量窗口及ADX缺口重启检查保留；跨段不能接续当作连续历史。跨行动的前瞻标签保持缺失。这只限定特征历史，绝不等于处置或解决实际持仓。原生账户继续在实际持有未知行动时失败；本轮成功账户未触发该类持有。','',
'风险调整动量在历史掩码之后重新执行原生横截面标准化，避免不可用历史参与有效名字的标准化。ADX输入保留同日名义高/收、低/收比例并乘因果特征收盘值，是研究输入而非可执行报价。桥接数据的OHLCV逐项与原冻结名义报价完全相同，旧事后TRI未带入。','',
'## 验证与因子分析','',
'63项新增特征/既有股息时钟检查通过；首次2个测试夹具错误（重复关键字、期末T+2日历不足）已修复，失败日志保留。此前717通过/1跳过的旧测试结果没有重新计为本轮运行。真实数据每标的3个历史截断和3种未来扰动（最终股息金额、FX、未来股价）均精确保持过去特征；Registry历史截断也精确一致。','',
'通过原生Registry重算既有风险调整动量与ADX14，按5/21交易日非重叠标签、全期/2024后重放，共8次factor_analysis。所有诊断使用相同可用横截面及前瞻标签，保留原生IC、分组净值和输入；分组为费用前未融资诊断，不能称净账户回报。没有新因子ID、符号反转、阈值或窗口选择。','',
'|窗口|标签h|因子|IC|IR|正IC比例|联合门槛|','|---|---:|---|---:|---:|---:|---|']
for r in factors:
    x=r['result']; lines.append(f"|{r['window']}|{r['horizon']}|{r['factor']}|{x['ic_mean']:.6f}|{x['ir']:.4f}|{x['ic_positive_ratio']:.2%}|未通过|")
lines += ['','8次均未达到IC>0.03、IR>0.5、正IC比例>55%的联合要求。正IC不等于稳定有效。账户检验是既有固定条件策略的重评估，未据此筛选因子；所有应用记录保持disabled。','',
'## 原生账户结果','',
'冻结50个案例后才运行账户：2窗口×2费用×3显式税率×4规则=48；另2个unknown-payment gross/zero等价控制。规则为原月度drop1基线、仅新买入要求ADX≥25且现有合格持仓豁免、topK入场/2K退出排名缓冲、2800月度100%目标基准。核心策略3等权槽位、80%预算，100000港币初始资金、整手、T+2、上一日成交量0.001、TTL5；标准费用50bps/最低15港币与10bps滑点，压力费用100bps/最低30港币与20bps滑点。税率0/10/20%只是同合同情景，不是用户税务身份结论。','',
'以下均为**标准费用、0税率情景、日历年化**，利润单位港币，回撤按初始资本和每日运行峰值计算；不是未来收益承诺。交易周期胜率包含费用和执行滑点，但排除非交易股息现金；股息计入总净值和利润。盈利月份另列，不和交易周期胜率混合。','',
'|窗口|规则|年化|绝对利润|最大回撤|完整交易周期胜率|盈利月份|','|---|---|---:|---:|---:|---:|---:|']
names={'off':'基线','adx25':'ADX25入场','buffer':'排名缓冲','benchmark':'2800月度目标'}
for window in ['full','replay']:
    for method in ['off','adx25','buffer','benchmark']:
        r=next(r for r in rows if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
        c=r['campaign_audit']['stats'];n=c['closed_campaign_count'];wins=round(n*c['net_campaign_win_rate']);m=r['monthly_nav_win']
        lines.append(f"|{window}|{names[method]}|{r['calendar_cagr']:.2%}|{r['absolute_profit']:,.2f}|{-r['max_drawdown']:.2%}|{wins}/{n} ({c['net_campaign_win_rate']:.2%})|{m['winning_months']}/{m['all_months']}|")
lines += ['','全期2021-01-04～2026-09-30，重放2024-01-02～2026-09-30。两个窗口重叠且都已反复观察，重放不是独立OOS；12个排名缓冲交易周期及单个基准周期不足以推断未来胜率。2800总利润包含股息，因此其交易价格周期胜率可能为0而总账户仍盈利。','',
'ADX在12个窗口/费用/税率配对中，年化、利润、交易周期胜率共同改善0/12；排名缓冲6/12通过（均全期），2024后全部失败。完整经济+campaign门槛和独立盈利月份门槛同样拒绝两个规则，不挑全期结果宣布成功。旧因子/策略失败记录保持，旧独立筛选仍是辅助历史证据。旧数据合同不同的所有历史前沿未全部重跑，不能宣称战胜它们。','',
'修正同时涉及股息知识时钟、付款资金、特征再投资和缺口掩码，旧账户与新账户差值不能单独归因为未来信息偏差。美股输入未受这次港股修复影响，既有v8原生结果保留，未重复计为本轮新回测或独立验证；港美股联合目标仍未满足。','',
f"核验{v['NAV_rows']:,}个原生净值行、{v['actual_fills']:,}笔实际成交、{v['source_clock_marks']:,}条原生股息估值。直接来源时钟算术核对每条实际股息权利及其税率、FX/最终转换时点、付款释放；用实际成交重建现金、冻结销售款和净值，不产生假想交易。最大净值误差{v['max_NAV_error']:.3g}港币，最大现金误差{v['max_cash_error']:.3g}港币。持仓选择用实际已买到持仓及前一收盘输入核对，重试、容量、整手、费用、期末清算和campaign费用归属均核验。50个state.success、50个backtest ok/recorded、50条真实SQLite bench及全部disabled逐项回读。",
'', '176个付款公告均早于各自除息日，所以本轮unknown-payment gross/zero路径理论相同；2个真实原生对照的6个财务文件均字节一致。验证器首次因复用辅助函数漏导入Path而中断，失败日志保留，修复后仅重跑验证，没有重跑或替换财务账户。','',
'![真实原生净值与回撤](figures/native_hk_nav.png)','',
'## 证据入口','',
'- `feature_protocol.json`、`features_prepared.json`：来源、完整掩码与因果验证。','- `factor_summary.json`及`runtime/factor_diagnostics_v1/`：8次原生工具和分组证据。','- `protocol.json`、`results.json`、`verified_accounts.json`：冻结配置、真实运行、核验账户。','- `native_validation.json`、`decisions.json`：SQLite/逐笔核对与拒绝判定。','- `runtime/accounts_v1/runs/*/`：真实config/SignalEngine/state/artifacts/bench回读。','- `agent/backtest/dividend_features.md`：新增本地原生特征API说明。','',
'下一步仍在研究范围：只对预先固定的机制组合或新的独立证据进行原生检验，不按某个好看的窗口改阈值；不绕过未知行动或因子稳定性不足，不把数据修复视为盈利完成。']
(HERE/'README.md').write_text('\n'.join(lines)+'\n')
save(HERE/'next_steps.json',{'goal_status':'ACTIVE','higher_return_profit_win_both_markets':'NOT_ACHIEVED','next_work':'Predeclare one mechanism-supported fixed combination or gather independent validation; retain all corrected controls and failure records; native lifecycle only',
    'native_unknown_actions_remaining':4,'independent_validation_missing':True,'orders_authorized':False,'deployment_authorized':False})
# Include new owner docs and every stable run artifact; exclude only transient caches.
protected={**p['protected_hashes'],**p['input_hashes'],**p['source_hashes']}
files=[file for file in HERE.rglob('*') if file.is_file() and '__pycache__' not in file.parts and file.name!='completion.json']
files += [ROOT/'agent/backtest/dividend_features.py',ROOT/'agent/backtest/dividend_features.md',ROOT/'agent/tests/test_dividend_features.py']
evidence={str(file):sha(file) for file in files}
all_hashes={**protected,**evidence}
for file,digest in all_hashes.items(): assert sha(file)==digest,file
save(HERE/'completion.json',{'schema':'causal-dividend-features-completion.v23','completed_at_utc':datetime.now(timezone.utc).isoformat(),
    'phase':'PROGRESS','goal_status':'ACTIVE','goal_achieved':False,'new_native_owner_modules':1,'local_extension_not_upstream':True,'new_test_execution':'63passed; prior717 not rerun',
    'feature_symbols':11,'sessions':2152,'dividend_source_contracts':176,'unresolved_actions':4,'factor_calls':8,'factor_joint_gate_passes':0,
    'native_runs':50,'native_successes':50,'actual_SQLite_benches':50,'account_NAV_rows':v['NAV_rows'],'actual_fills':v['actual_fills'],'source_clock_marks':v['source_clock_marks'],
    'US_new_runs':0,'new_independent_OOS':False,'new_alpha_candidates':0,'all_artifacts_disabled':True,'orders':0,'services_changed':0,'commits':0,'pushes':0,
    'protected_hashes':protected,'evidence_hashes':evidence,'unique_verified_files':len(all_hashes)})
print({'phase':'PROGRESS','goal':'ACTIVE','native_runs':50,'factor_calls':8,'protected_files':len(protected),'evidence_files':len(evidence),'unique_verified_files':len(all_hashes)})
