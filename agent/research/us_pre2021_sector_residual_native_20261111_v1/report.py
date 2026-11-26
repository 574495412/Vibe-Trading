"""Render the verified native findings, including the cross-window failure."""
from common import HERE,read,save


def main():
    r=read(HERE/'results.json');p=read(HERE/'protocol.json')
    names={'full':'原三因子组合','residual':'行业评分残差','benchmark':'独立 SPY'}
    lines=['# 原三因子组合的行业评分残差研究','',
        '固定的行业处理没有跨区间改善收益／回撤。2021–2022 年，标准成本年化从 18.77% 降至 −0.10%，最大回撤从 20.14% 加深至 33.68%；2023–2026 年 9 月，年化从 27.55% 降至 21.59%，回撤从 27.26% 降至 18.77%。后期的回撤改善不足以挽救前期失败。候选不晋级，保持原信号方向、权重和规则。', '',
        '| 窗口 | 组合 | 成本 | 日历年化 | 最大回撤 | 总收益 |','|---|---|---|---:|---:|---:|']
    for cohort in ['early','later']:
        for a in [a for a in r['accounts'] if a['cohort']==cohort]+r['benchmarks'][cohort]:
            lines.append(f"| {'2021–2022' if cohort=='early' else '2023–2026.09'} | {names[a['policy']]} | {'标准' if a['cost']=='standard' else '压力'} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {a['total_return']:.2%} |")
    lines+=['','![实际原生净值和回撤](native_results.png)','',
        '所有股票方案用原始 2020 年 12 月固定 505 成员与同一可观察资格；每个窗口独立从 USD10,000 起资，整股、现金结算、Top10、月末收盘决策、下一实际 XNYS 开盘执行、每月最多主动替换 1 只，期末清仓。标准佣金 30bp、最低 USD1、滑点 10bp，压力各项翻倍。股票和独立 SPY 账户统一排除现金分红，保留必要拆股和原有股东本金处理。未进行市场数据下载或全池分红补数。', '',
        '唯一新假设：对原三因子完整组合分数，以每期截距及冻结的 2020 行业分类虚拟变量做 OLS，使用未标准化的残差重新排序。原 M/A/F 因子、组合权重和缺 F 回退完全不变。原生 `neutralize_factor` 输出与逐行业扣均值独立公式最大误差低于 1.8e-15；505 列和每期评分可观察资格完全一致，扰动未来评分不影响过去残差。没有使用未来标签或后续行业分类拟合。', '',
        '参考 GitHub Alphalens 固定提交 `77084f1e4c2c0be407e032d444fb19e4be4b0f37` 的组内去均值思想，Apache-2.0 来源及字节已归档。[固定源码]('+p['references'][0]+')。Alphalens 的 group_adjust 还对多空分组总权重归一化；本地实验仅复用去行业共同成分的思想，经原生接口做 long-only Top10，不是 Alphalens 多空组合或论文收益复现。', '',
        '| 全窗口预测诊断 | 原分数 IC／IR | 行业残差 IC／IR | 两者门槛 |','|---|---:|---:|---|']
    for cohort in ['early','later']:
        a=next(x for x in r['predictive'] if x['cohort']==cohort and x['policy']=='full')
        b=next(x for x in r['predictive'] if x['cohort']==cohort and x['policy']=='residual')
        lines.append(f"| {cohort} | {a['ic']:.6f}／{a['ir']:.4f} | {b['ic']:.6f}／{b['ir']:.4f} | 均未通过 |")
    lines+=['',
        '完成 16 次实际 factor_analysis（前期 all/train/replay × 2 分数，后期 all/4年度 × 2 分数），逐期 Spearman 复算通过。完整分组收益路径与 IC 文件均保留。门槛仍为平均 IC >0.03、IR >0.5、正 IC 比例 >55%。后期 IC 稍有提高，仍不满足预测门槛。经济门槛要求两个窗口、两档成本均相对原组合提高 CAGR 且回撤不加深，结果失败。', '',
        '| 标准成本实际持仓 | 平均最大行业占 NAV | 峰值行业占 NAV | 股票部分平均行业 HHI |','|---|---:|---:|---:|']
    for x in r['exposure']:
        if 'standard' not in x['key']:continue
        lines.append(f"| {x['key']} | {x['average_max_sector_share_of_NAV']:.2%} | {x['peak_sector_share_of_NAV']:.2%} | {x['average_sector_HHI_of_stock_book']:.4f} |")
    lines+=['',
        '原生 `positions.csv` 是成交后的市值／NAV 权重，行业归因直接聚合这些实际权重。前期行业集中度下降，但收益和回撤更差；后期平均最大行业占比反而从 32.08% 升至 36.43%。因此评分行业均值为零不能被称作持仓行业中性，也不能把分散本身当作已验证的收益来源。无法用原始 2020 分类识别的收到证券单列未知，不赋予今天的行业。', '',
        '8 个原生现金账户、8 条实际 SQLite initial bench 全部成功。每个账户完成后立即核对逐日现金、股数、费用、目标和 NAV；另行读回成功状态及 bench。4 个原组合复跑与已封存基线的自身 NAV／收益／回撤精确一致，成交、交易、持仓、目标、资金、行动 6 类文件逐字节一致。没有把外部计算的账户注册成原生收益。', '',
        '本地工作流版本为已安装 `vibe-trading-ai 0.1.18`，HEAD `915f2713e2d5476a26663c69f32c5a9a1d4bea64`，脏工作树保留。沿用已有原生现金引擎和 SignalEngine 接口，新增的是研究编排与评分变换。原生 Registry 中三项组件的原定义未改。14 个本批研究克隆全部 disabled，假设标为 rejected。初始编排沿用了风险预算文字模板，已用原生 API 修正描述性元数据，原始创建回执、修正前后记录和全部金融输入保持可查，没有改写策略规则或回测结果。', '',
        '本轮 GitHub 源码抓取 3 次，市场数据请求 0 次；没有新增可读 X、YouTube 或抖音内容，不把搜索链接算作完成学习。使用既有条件化发布商行情和名义单位，冻结 2020 行业分类不追溯后续变化，历史已被观察，不是独立样本外或完整时点数据认证。港股已有组合失败继续保留，本轮未用美股结果替代港股证据。', '',
        '本轮明确排除“只去掉行业共同成分就能稳定降低风险”的候选。后续优先研究新的、可复核经济机制和因子互补性；不按后期这一赢家片段改阈值、行业、方向或权重，不恢复低优先级分红补数。', '',
        '证据：[冻结协议](protocol.json) · [原生账户与完整验证](results.json) · [预测诊断](screen_summary.json) · [来源](sources.json) · [基线后期报告](../us_pre2021_later_validation_20261111_v1/README.md)。运行 `verify.py` 复核封存字节。总体研究目标仍未完成。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    save(HERE/'progress.json',dict(previous_goal_turn='progress',previous_evidence='Sealed later-period8 and risk-budget12 actual native accounts with recorded benches',
        current_goal_turn='progress',current_evidence='16 actual native diagnostics,8 native accounts/benches and independent score/account/sector exposure verification',
        next_direction='Source-backed complementary factor hypothesis; no post-result rescue of sector residual or variance-budget failures',
        broader_goal_complete=False))
    print('REPORTED cross-window failure and actual sector exposures;goal incomplete')


if __name__=='__main__':main()
