"""Report a source-faithful annual-delay component and retained failures."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save


def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');assert r['candidate_rejected']
    cases={(a['cohort'],a['policy'],a['cost']):a for a in r['accounts']};assert len(cases)==12
    fits=sum(v['independent_asset_year_fits'] for v in r['annual_fit_verification'])
    fig,axes=plt.subplots(2,2,figsize=(13,8),sharex='col',gridspec_kw={'height_ratios':[2,1]})
    colors={'full':'#246b80','common':'#d99d44','augmented':'#4c916c'}
    for col,cohort in enumerate(p['cohorts']):
        for policy in p['policies']:
            a=cases[cohort,policy,'standard'];e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True)
            ls='--' if policy=='common' else '-'
            axes[0,col].plot(e.index,e.equity/10000,label=policy,color=colors[policy],lw=1.6,ls=ls)
            axes[1,col].plot(e.index,e.drawdown*100,color=colors[policy],lw=1,ls=ls)
        axes[0,col].set_title('2021 - 2022' if cohort=='early' else 'Jan 2023 - Sep 2026',loc='left');axes[0,col].legend(frameon=False)
    for ax in axes.ravel():ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    axes[0,0].set_ylabel('Native NAV / initial USD10,000');axes[1,0].set_ylabel('Drawdown (%)')
    fig.suptitle('Original blend + annual daily price delay | fixed75/25, observed cohort',x=.07,ha='left')
    fig.text(.07,.015,'All12 native accounts completed. Common-mask controls overlap original financial paths. Standard costs; no independent OOS claim.',fontsize=8)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    lines=['# 年度日频价格延迟D1：新增因子组合未通过验证','', '本轮停止执行参数搜索，去重已有盈利、现金流和低资产增长研究后，新增一个不同机制的价格延迟因子。32次原生因子分析、12个原生账户／12条initial bench完成，全部成功；预测与双对照经济门槛均未通过，不调方向、窗口、权重救回。','', '## 源定义与本地实现','', '固定OpenSourceAP/CrossSection提交`9f053398c4995651d822e90d81526d0644c6f3e5`的PriceDelayRsq。源码与SignalDoc明确对应一年日频个股D1：每年7月，用前一年7月至本年6月的日度股票超额收益，分别回归于截距＋当日市场超额收益，以及截距＋当日市场超额收益＋四个实际交易日滞后项。','', '`D1 = 1 − R²（仅当日市场） / R²（当日市场＋4个滞后项）`。SignalDoc方向为正，源组合持有12个月。6月决策仍使用旧年度估计，7月月末才在本地月度决策中启用新估计。此定义不是周频延迟，也不是原论文更复杂的两阶段组合版本。','', '新增本地原生模块`backtest.loaders.price_delay_inputs`和Registry `core_equity_price_delay`，要求完整XNYS年度窗口、同一组嵌套回归样本，新的年度估计缺失时不沿用旧值。退化／不可能R²保持未知。GPLv2源代码仅阅读定义，没有复制或执行；独立实现数值代数。源代码允许部分观测，本地严格完整年度要求是明确差异。','', '## 原生收益账户','', '|窗口|配置|标准成本年化|最大回撤|压力成本年化|最大回撤|','|---|---|---:|---:|---:|---:|']
    for c in p['cohorts']:
        for policy in p['policies']:
            a=cases[c,policy,'standard'];b=cases[c,policy,'stress']
            lines.append(f"|{c}|{policy}|{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}|{b['calendar_cagr']:.2%}|{b['max_drawdown']:.2%}|")
    lines+=['','full为原3因子及原资格；common只保留年度D1可观察股票、评分不变；augmented为75%共同池原评分百分位＋25%正向D1百分位，通过native explicit combination生成。USD10000、原505股、Top10、月度最多替换1个实际持仓、整股、现金结算、费用滑点及终止／股东权利合同不变。现金分红沿用既有排除口径。窗口分别为2021-01-04至2022-12-30、2023-01-03至2026-09-30，各自重新起资，不能串联成账户业绩。','', 'common与full在两个窗口、两档成本下均得到相同财务路径，说明本次覆盖变化没有改变实际原组合账户结果。加入D1前期降低收益且加深回撤；后期虽然回撤较低，收益损失很大。8项对照比较须全部提高CAGR且回撤不恶化，结果失败。12次实际账户只有8条不同财务路径，不是12个独立Alpha。','', '![实际原生账户](native_results.png)','', '## 预测、覆盖和核验','', '|窗口|评分|次月IC|IR|正IC比例|月度行数|','|---|---|---:|---:|---:|---:|']
    for a in r['predictive']:lines.append(f"|{a['cohort']}|{a['score']}|{a['IC']:.6f}|{a['IR']:.4f}|{a['positive_ratio']:.2%}|{a['monthly_observations']}|")
    lines+=['', '正方向D1前期IC约0.0223、后期约−0.0421；新增组合也未达到冻结IC>0.03、IR>0.5、正IC比例>55%的跨窗口门槛。年度分数每月重复，24／45个月度行不能当成独立年度实验；仅3个前期、5个后期年度拟合版本，2022年还在两个窗口重复。','', '|窗口|原合格股票月|D1共同股票月|共同池月度最少／最多|独立回归核对股票年度|','|---|---:|---:|---:|---:|']
    for a in r['annual_fit_verification']:lines.append(f"|{a['cohort']}|{a['original_eligible_stock_months']}|{a['common_stock_months']}|{a['common_min']} / {a['common_max']}|{a['independent_asset_year_fits']}|")
    lines+=['', f'合计{fits}次窗口—股票—年度核对（含493个2022年重复股票年度，去重3416个），以相关系数平方和独立正规方程复核受限／完整R²，最大误差约1.78e-15；两窗口2022年重叠的493只股票R²完全一致。扰动年度结束后的未来输入不改变直到下一次6月仍在使用的旧估计。新生CARR、OTIS、VNT沿用原已确认证券历史边界，不借用上市前价格。14项年度时钟、缺失、退化、Registry依赖和未来隔离测试通过。', '', '32条IC序列和五组曲线逐项独立复算。分组净值是无成本标签诊断，不能当作可成交多空收益。原始4个账户复跑的8类财务文件与上一轮逐字节相同；所有账户完成后立即独立核对股数、目标、费用、现金和NAV，再读回成功状态及实际SQLite bench。原生hypothesis/config/SignalEngine/backtest/link链真实执行，未用外部模拟器替代。', '', '## 资料和限制','', f"[固定GitHub实现]({p['references'][0]}) · [原论文摘要与书目信息]({p['references'][1]}) · [来源与许可证](sources.json) · [冻结协议](protocol.json) · [账户与全部诊断](results.json)", '', '已有盈利、现金流和投资因子失败继续保留，没有重新包装成新因子。股票收益使用现有条件化发行商经济价格代理，市场超额收益与RF复用French202609归档；聚合French数据不是个股CRSP复现。当前抓取版本、原固定505股、历史身份／公司行动、价格调整与账户排除现金分红等边界不被年度回归消除。没有完整原论文数据与收益复制，也没有独立样本外。', '', '本轮新增行情、分红和事件请求均为0，固定抓取3份代码／定义／许可证文件，另做1次仓库树元数据定位。首轮准备因父元数据字段名含panels前缀而未创建协议，已在任何新增因子或账户结果前修正，原错误日志保留；未改变金融规则。所有本地研究克隆停用，没有订单、部署或服务改动。', '', '保留原慢速三因子参考与完整失败证据；此价格延迟组合不进入模拟或实盘准入，不继续搜索反方向或权重。总体高收益／较好回撤目标仍未完成。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'factor_classification.json',dict(registry_id='core_equity_price_delay',stage='research',source_sign=1,raw_prediction_gate=False,blend_prediction_gate=False,blend_economic_gate=False,new_native_factor=True,global_registry_not_activated=True,source_reproduction=False,annual_fit_oracle_count=fits,closed_hypothesis='Reject frozen annual-delay blend;no sign,window orweight rescue',goal_complete=False))
    print('REPORTED12 native benches;8 distinct paths;32 diagnostics;',fits,'annual fit oracles;candidate rejected')

if __name__=='__main__':main()
