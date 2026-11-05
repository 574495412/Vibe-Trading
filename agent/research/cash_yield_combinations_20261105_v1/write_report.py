"""Render the final economic screen without changing its registered contract."""
from .register import HERE, read


def run():
    assert not (HERE / 'README.md').exists()
    result = read(HERE / 'evaluation.json')
    assert set(result['candidate_status'].values()) == {'REJECTED'}
    rows = {r['candidate']: r for r in result['outcomes'] if r['cost'] == 'normal'}
    double = {r['candidate']: r for r in result['outcomes'] if r['cost'] == 'double'}
    labels = {'cash_yield_quality_blend': '现金流估值＋质量',
              'cash_yield_trend_confirmation': '现金流估值＋正趋势确认'}
    table = '| 策略 | 正常成本累计 | 双倍成本累计 | 正常成本最大回撤 | 2025年以来收益 | 平均实际股票敞口 |\n|---|---:|---:|---:|---:|---:|\n'
    for name, label in labels.items():
        m, d = rows[name]['metrics'], double[name]['metrics']
        table += f"| {label} | {m['total_return']:.2%} | {d['total_return']:.2%} | {m['max_drawdown']:.2%} | {m['holdout_return']:.2%} | {m['average_gross']:.2%} |\n"
    for name in ['SPY_full_monthly', 'QQQ_full_monthly']:
        m = next(r['metrics'] for r in result['controls'] if r['cost'] == 'normal' and r['strategy'] == name)
        d = next(r['metrics'] for r in result['controls'] if r['cost'] == 'double' and r['strategy'] == name)
        table += f"| {name} | {m['total_return']:.2%} | {d['total_return']:.2%} | {m['max_drawdown']:.2%} | {m['holdout_return']:.2%} | {m['average_gross']:.2%} |\n"
    controls = '| 对照 | 正常成本累计 | 最大回撤 |\n|---|---:|---:|\n'
    for row in result['controls']:
        if row['cost'] != 'normal' or row['strategy'].startswith(('SPY', 'QQQ')):
            continue
        m = row['metrics']
        controls += (f"| {row['strategy']} | {m['total_return']:.2%} | {m['max_drawdown']:.2%} |\n" if m else
                     f"| {row['strategy']} | 完整收益未知：{row['failure']} | 未知 |\n")
    text = '''# 现金流估值组合：放宽门槛后的含成本结果

两种事前固定的组合，在正常和双倍成本下都未通过收益筛选。其完整账户收益及2025年以来历史留出段收益均低于SPY。本批没有新增模拟准入或真实订单。累计23种组合研究仍未实现本轮寻找更强组合的目标；这不表示此前所有组合的每一项收益都低于SPY。

## 规则和可比口径

本族在计算新目标及收益前，按用户“放宽标准”的要求冻结收益优先门槛：两档成本下均需完整收益超过SPY及同目标仓位SPY、2025年以来超额为正、最大日回撤不超过35%，且不能被所需单因子对照在收益和回撤两项同时支配。年度分段继续报告，不要求四段中赢三段。旧21种组合的原门槛与失败记录保持原样。

研究期2023-01-03至2026-09-30，939个交易日，初始资金10万美元。沿用2022年末固定历史发行人、次日开盘月度交易、整股、已结算现金、无借款和未完成DAY订单到期。正常费用30bp、滑点10bp、最低1美元；双倍60/20bp；现金股息税假设30%。这些是研究成本假设，不是券商历史收费凭证。

估值质量组合按OCFY与Q行业排名各50%选前50个发行人，每个目标2%。趋势确认组合在同一OCFY/Q/M12共同范围内，仅保留M12严格大于零的公司，再按原共同范围计算的OCFY行业排名选前50名；不在过滤后重新排名。45期共同范围351—394家公司，正趋势范围122—339家。

OCFY是原始年度经营现金流除以“已披露股数×名义股价”市值代理。它包含负数，缺失不补零；不是准确实时流通市值。股数遵守报告受理后1小时可用、183天观察新鲜度和明确的整数拆股规则。SIVB停牌限制在既已生效且已公开后阻止新目标，实际停牌时已有持仓则停止不支持的账户，不能用OTC报价假定普通交易所账户可成交。

## 完整账户结果

''' + table + '''
估值质量比纯估值共同范围52.47%少赚，但回撤也低；趋势确认比同范围纯动量66.46%少赚，回撤同样略低。这些权衡不满足本族跑赢SPY的首要条件。不能把“两维未被同时支配”解释为证明组合增益。

目标仓位SPY在本族均为100%，与全仓SPY相同，不是实际股票敞口匹配。组合实际平均敞口约87%和78%，较低回撤不能直接解释为选股优势。这里只据完整账户淘汰；没有宣称分离了选股与现金拖累。

正常成本质量组合的描述性超额对数增长区间包含零，趋势确认组合的区间在零以下。采用21交易日成对区块、2000次抽样、固定种子及两候选Bonferroni调整；历史已用于多轮方向选择，这不是整个研究历程的独立显著性检验。

## 单因子及范围对照

''' + controls + '''
所有晋级所需单因子对照已完整。等权与市值代理权重两个额外诊断仍在GEHC分派处不完整；没有将未知填成零或声称已完成等权与市值权重归因。两候选的SPY收益门槛失败已明确，不依赖这两个诊断补完。

## 数据补齐、压力情景与验证

本轮先完成两项估值输入OCFY和FCFY；后者共同覆盖不足，本族未把它设为硬性输入。22,500个发行人月份完整分母中，OCFY可用86.13%，FCFY可用57.08%。独立核对22,410个股数状态、20,494个市值代理及44,820个收益率值或未知状态；485个公司整体股数事实与留存年度封面一致。季度原文并未全部认证，当前API也不是逐日历史快照。

首轮64个场景中44个完整、20个中断。PHIN补齐后的12个重放仍在APTV或MMM行动处中断；再补齐后12个全部完整。88次尝试共56个完整场景、32个保留的不完整前缀；最终64个不同配置中56个完整，8个额外诊断仍未知。中断尝试不冒充新增策略或独立样本。

BorgWarner每5股分派1股PHIN、3M每4股分派1股SOLV、Aptiv每3股分派1股VGNT。依据已保存的事前公告和完成申报恢复权益，不修改冻结目标。沿用既定模型：分派日收盘标记权益，下一交易日开盘出售、扣成本并等待结算，碎股采用现金等价近似；实际券商交付及碎股付款时刻未知。

SOLV价格直接来自固定GitHub包；PHIN与VGNT在该包中缺失，改用直接下载的Yahoo原始OHLC，并核对窄/宽窗口重叠及后续拆股。两次同源捕获不是独立行情认证。PHIN的Nasdaq空响应也保留，没有把它当作第二来源验证。

将未确认交付的建模权益及应收款置零，并重新走完整路径，质量组合正常成本收益42.66%，趋势确认25.56%；与标准模型相差5.30和7.14个百分点，属于有实质影响的假设，但两种情景均未跑赢SPY。该压力情景不是所有交付和再投资路径的严格上下界。

独立账本复算59,832个日状态、93,305笔普通模型成交，所有现金/NAV差异低于1e-20美元；另核对8条基准路径。形成过程独立核对720个目标配置、363,600个权重。估值输入10项行为测试、本族5项排名与目标测试和2项停牌处理测试通过。算术一致不等于外部报价、原生公司行动执行或券商成交已认证。

## 后续和边界

保留本族失败，不再调这两组权重、趋势门槛或窗口。下一步应减少重复叠加旧年度财务水平，优先调查不同的信息来源或组合构造机制，并继续报告SPY、单因子和更强的QQQ机会成本对照。若没有竞争力，直接保留失败；只有经济候选通过后才补原生执行及独立模拟观察方案。

旧观察进程在本批完成时仍存活，18份受保护文件保持原哈希，真实订单关闭。历史模型收益不能称为实盘盈利。

## 证据入口

'''
    for name, label in [('protocol.json', '事前协议'), ('evaluation.json', '完整评价与逐期指标'),
            ('formation/verification.json', '目标独立核对'), ('screen_audit/verification.json', '首轮独立账本'),
            ('screen_phin_audit/verification.json', '第一次来源补全账本'),
            ('screen_distributions_audit/verification.json', '最终分派补全账本'),
            ('distribution_screen_amendment_v3.json', '分派处理、原始来源及近似'),
            ('screen_completion.json', '封存与全部文件哈希')]:
        text += f'- [{label}]({HERE / name})\n'
    text += f'- [估值输入研究]({HERE.parent / "reported_shares_inputs_20261105_v1/README.md"})\n'
    (HERE / 'README.md').write_text(text)
    print({'report': str(HERE / 'README.md')})


if __name__ == '__main__':
    run()
