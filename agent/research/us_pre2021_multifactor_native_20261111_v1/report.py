"""Report verified native account artifacts, not independent account estimates."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha


def main():
    verified=read(HERE/'account_verification.json');diagnostics=read(HERE/'diagnostic_verification.json')
    assert verified['actual_initial_bench_rows']==8
    accounts=verified['completed_accounts'];lookup={(r['policy'],r['cost']):r for r in accounts}
    names={'combined':'动量＋加速度＋申报反应','momentum':'纯动量','acceleration':'动量＋加速度价格组合','benchmark':'SPY现金账户'}
    english={'combined':'Full blend','momentum':'Momentum','acceleration':'Price blend','benchmark':'SPY'}
    results=[]
    for r in accounts:
        result={k:r[k] for k in ['policy','cost','calendar_cagr','max_drawdown','total_return','final_value','run_dir','artifact_id']}
        results.append(result)
    primary=[r for r in diagnostics['results'] if r['history']=='disclosed_predecessor' and r['split']=='all']
    combo=next(r for r in primary if r['factor']=='combined')
    sensitivity=next(r for r in diagnostics['results'] if r['history']=='security_epoch_reset' and r['split']=='all' and r['factor']=='combined')
    save(HERE/'summary.json',dict(period=['2021-01-04','2022-12-30'],capital_usd=10000,original_cohort=505,
        return_contract='Actual native cash-account price-return scenario excluding all cash dividends; noncash rights and transaction costs retained',
        accounts=results,factor_analysis_calls=36,combined_predictive=combo,security_history_sensitivity=sensitivity,
        actual_bench_records=8,account_verification_path=str(HERE/'account_verification.json'),account_verification_sha256=sha(HERE/'account_verification.json'),
        cloned_local_artifacts_disabled=33,independent_oos=False,source_vintage_certified=False,production_eligible=False,broader_goal_complete=False))
    figure,(ax,ic_ax)=plt.subplots(2,1,figsize=(11,8),gridspec_kw={'height_ratios':[2,1]},layout='constrained')
    for policy in names:
        row=lookup[policy,'standard'];f=pd.read_csv(Path(row['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True)
        ax.plot(f.index,f.equity/10000,label=english[policy],linewidth=1.6)
    ax.set(title='2021-2022 native accounts | cash dividends excluded | standard costs',ylabel='Account NAV / initial USD10,000')
    ax.legend(ncol=4,frameon=False);ax.grid(alpha=.2)
    for factor,label in [('combined','Full blend'),('momentum','Momentum')]:
        row=next(r for r in primary if r['factor']==factor);path=Path(row['native_result']['output_dir'])/'ic_series.csv'
        f=pd.read_csv(path,index_col=0,parse_dates=True).iloc[:,0]
        ic_ax.plot(f.index,f,marker='o',markersize=3,linewidth=1,label=label)
    ic_ax.axhline(0,color='gray',linewidth=.7);ic_ax.legend(frameon=False,ncol=2)
    ic_ax.set(title='Native rank IC versus next-month returns',xlabel='Signal observation month-end',ylabel='Spearman IC');ic_ax.grid(alpha=.2)
    figure.savefig(HERE/'native_results.png',dpi=160);plt.close(figure)
    table=['| 策略 | 标准成本年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    for policy,title in names.items():
        a=lookup[policy,'standard'];b=lookup[policy,'stress']
        table.append(f"| {title} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {b['max_drawdown']:.2%} |")
    text='\n'.join(['# 不计现金分红，完整组合仍取得正收益；预测稳定性尚未通过','',
        f"2021—2022 年，冻结的动量、加速度、申报反应组合在不计现金分红、扣除交易成本的原生账户中，累计收益 {lookup['combined','standard']['total_return']:.2%}，按实际日历跨度年化 {lookup['combined','standard']['calendar_cagr']:.2%}，最大回撤 {lookup['combined','standard']['max_drawdown']:.2%}。这表明本次历史账户的正收益并不依靠现金分红入账。组合 IC 为 {combo['native_result']['ic_mean']:.6f}、IR 为 {combo['native_result']['ir']:.4f}，没有通过冻结的预测力门槛，仍为研究结果。",'',
        '## 同口径原生账户结果','',*table,'',
        '股票池为 2020 年末固定的 505 个成员，测试 2021-01-04 至 2022-12-30。所有账户均为 USD10,000、现金、整股，月末信号、下一交易日开盘执行；股票策略 Top10、每月最多一次自主替换，沿用原生结算和资本约束。标准佣金30bp、每笔最低USD1、滑点10bp；压力情景将费用和滑点加倍。年化按原生净值、初始资金与实际日历天数计算，不与引擎按252根日线的年化混用。','',
        '现金分红在全部策略及独立 SPY 账户中统一排除，没有把未知实际分红认证为零。拆股、分拆、并购本金等非现金或终止权益继续保留；此结果不是完整股东总回报，也不应与旧的2022年构成股票池收益直接比较或归因。分组因子净值是预测诊断，不能替代这里的含成本账户结果。','',
        '![原生净值和IC](native_results.png)','',
        '## 完整候选已实际通过原生流程执行','',
        '36 次 Registry/factor_analysis 诊断覆盖完整三因子候选及对照、两种证券历史假设、all/train/replay 三段。全部保留505列、24个非重叠月度前瞻标签，没有用标签可用性屏蔽账户信号。申报输入仅使用既有缓存，共10,835个已知且完成的观察窗口；缺失申报沿用已冻结的价格组合回退，没有再做全量资料抓取。','',
        f"完整组合 IC {combo['native_result']['ic_mean']:.6f}、IR {combo['native_result']['ir']:.4f}；证券时期重置情景 IC {sensitivity['native_result']['ic_mean']:.6f}、IR {sensitivity['native_result']['ir']:.4f}，均低于 IC>0.03、IR>0.5 的门槛。两种历史规则在观察新结果前已固定，没有按表现挑选；账户主情景采用披露承继历史，并不声称复原了 CRSP 永久证券编号。",'',
        '八个最终账户均走完 hypothesis、configuration、SignalEngine、native backtest、结果链接，并读回实际 SQLite 初始 bench 记录。现金、持仓、净值、目标与费用路径审计全部通过。辅助脚本只准备输入、核对或报告，没有另建收益模拟器。模型使用项目本地权益账户和组合扩展，不是上游Qlib或某篇论文收益的复现。','',
        '## 只处理真正阻塞持仓的事件','',
        '原含分红口径的六个股票账户分别因 CARR、WST、TT 的未确认现金资料中止；失败前缀没有作为完整收益。改用明确的不计现金分红口径后，组合、价格组合和SPY完成，纯动量实际持有的NVDA四拆一成为唯一剩余阻塞。依据发行人FAQ补齐该股数处理后，八个账户全部完成。没有为了跑通而删除股票、修改选股权重或忽略拆股。','',
        '最终组合只触发LB分拆；纯动量触发NVDA拆股、LB分拆和FTNT拆股；价格组合触发FTNT拆股。LB子股沿用现有原生研究模型的交付及次日出售规则，不认证实际托管或碎股现金收入。补NVDA后，另外六个已完成账户的六类财务文件逐字节一致，说明修复没有改变未持有该事件的对照。','',
        '历史失败、被排除的现金事件和原始来源均保留。共33个孤立研究注册已禁用，未改变交易服务或真实账户。收益仍受当前历史数据版本、既有候选筛选和有限年份约束，不构成独立样本外验证或部署依据。','',
        '下一步优先用已有数据扩展同一候选的跨期表现和持仓贡献验证，只有实际持仓且足以改变结论的事件才继续补资料；不恢复全量小额分红审计。整体港美股研究目标仍未完成。','',
        '机器证据：[summary.json](summary.json)、[diagnostic_verification.json](diagnostic_verification.json)、[account_verification.json](account_verification.json)、[price_return_account_plan.json](price_return_account_plan.json)。',''])
    (HERE/'README.md').write_text(text)
    print('REPORTED8 actual native accounts;36 factor diagnostics;cash dividends excluded;predictive gates failed')


if __name__=='__main__':main()
