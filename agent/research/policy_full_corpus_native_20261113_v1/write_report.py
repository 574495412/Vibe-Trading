"""Write a timestamped progress report without claiming the live job completed."""
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text())


def main():
    if (HERE/'runtime/terminal.json').exists() and (HERE/'terminal_audit.json').exists():
        from write_terminal_report import main as write_terminal_report
        return write_terminal_report()
    pointer=read(HERE/'latest_checkpoint.json');checked=read(pointer['path'])
    progress=read(HERE/'runtime/progress.json');prep=read(HERE/'preparation_summary.json')
    reason_rows='\n'.join('| '+k+' | '+str(v)+' |'for k,v in checked['unknown_reasons'].items())
    text=f'''# 政策新闻：全历史来源采集进行中

研究目标仍为原完整账户口径下扣费日历年化至少50%、最大回撤不超过25%。
本目录在补齐新闻输入，尚无新增因子分析、资金账户或bench，不能作为新收益结论。

## 已冻结的完整范围

固定2022美国495股，来源日期2022-01-01至2026-09-30，共6,229条发行人候选，
5,933条元数据可进入原文核验，296条保持元数据未知。
来源是既有SEC Item8.01“其他事件”索引，包含财报重叠、修订、时间冲突，
并未按股价筛选。完整枚举此缓存清单不等于认证完整SEC或媒体新闻覆盖；
既有历史索引分块的日期／数量缺口、外链附件与未申报事件仍未补齐。

全量预检发现旧汇总把全局唯一申报号写成6,229，正确值为6,228。
共享申报`0001109357-22-000003`同时出现在EXC和CEG两个发行人的索引中。
新流程用CIK＋申报号保留6,229条发行人记录，同时保留共享来源关系，
不会覆盖一家公司或把共享申报算作独立新闻。旧报告没有改写，
首次预检失败也保存在[prepare.log](prepare.log)，更正见
[prior_accession_count_correction.json](prior_accession_count_correction.json)。

## 当前观察快照

进度文件时间：`{progress['updated_at']}`。
独立快照时间：`{checked['checked_at']}`，该时刻已验证采集进程实际存活。

| 项目 | 数量 |
|---|---:|
| 当前进度已处理／全部候选 | {progress['attempted']}／6229 |
| 当前进度原文可进入语义复核 | {progress['counts'].get('primary_source_ready_for_semantic_review',0)} |
| 当前进度未知 | {progress['counts'].get('unknown',0)} |
| 独立校验已完成的前缀 | {checked['committed_prefix_checked']} |
| 该校验前缀的成功原文／联合申报原文 | {checked['admitted_source_documents']}／{checked['multi_filer_source_documents']} |
| 该校验前缀的新请求状态 | {checked['source_status_counts']} |

| 校验前缀中的未知原因 | 数量 |
|---|---:|
{reason_rows}

这是带时间戳的运行快照，后续实时计数见[runtime/progress.json](runtime/progress.json)。
完成状态必须查看实际进程／会话及`runtime/terminal.json`，不能仅凭进程记录文件
宣布仍在运行或已完成。当前未封存完整语料，尚未验证整个历史覆盖。

## 原生输入扩展及验证

本地项目版本0.1.18，Git提交`915f2713e2d5476a26663c69f32c5a9a1d4bea64`。
这些是项目原生加载模块的本地扩展，不是上游投资策略。

`sec_policy_documents`新增显式联合申报接口：每个FILER须有唯一有效CIK／名称，
目标CIK必须准确出现一次；保留全部其他申报主体，不认证目标是正文唯一主体，
也不自动确认政策关系。默认仍拒绝联合申报；正文同时支持实际观察到的
`Item. 8.01`标题标点。

80项相关测试通过。以相同封存字节离线复核：原256份成功原文的默认校验证据
完全一致；36份联合申报头部可在显式接口下定位准确目标；原1份标题格式失败
得到修复。旧失败、原文、源哈希及经济结论均保持原样，见
[pilot_native_reconciliation_final.json](pilot_native_reconciliation_final.json)。
独立快照另外核对SEC机器元数据、全部FILER身份、原始／压缩字节及接收时钟。

## 采集与后续研究约束

原生SEC客户端串行、至少一秒限速、单响应最多2MiB；403／429全局停止，
没有替代路由、身份切换或自动重试。冻结来源目录有999个可复用成功URL，
5个既有未成功URL保持未知，不重新请求。每个新URL最多一次请求，
请求回执、未成功状态和原始字节全部保留；只对本任务新建的关闭文件作无损压缩。
当前任务设256MiB目录上限和768MiB可用空间下限，不清理其他工作区的数据。

关键词只产生待复核清单，命中不等于政策冲击，未命中不等于无事件。
联合申报和其他公司提及仍需精确公司关系及限定说明；没有自动情绪分数。
先前季度的21份复核／11份直接文档关系仍是独立封存的输入证据，
不能代替本目录尚未完成的全历史语义审核。

本次无新增市场数据请求、专项分红／公司行动采集、订单、部署或运行服务变更。
混合“其他事件”原文可能顺带讨论分配或公司行动，不提取为新会计输入。
历史档案及接收后一小时处理假设不认证历史首次可得或语义处理时钟。

原USD10,000／2023-04-03至2026-09-30／固定495股／整数股无杠杆现金账户／
原成本及双倍成本／全部现金分红排除口径保持不变。
原基准34.40%年化／19.98%回撤和全部失败记录未改写，50%／25%目标仍未达到。
数据与语义输入完整、规则冻结后，个股因子继续走Registry／factor_analysis，
组合走支持的SignalEngine／hypothesis／config／实际backtest／link／SQLite bench。

证据：[冻结协议](protocol.json)、[全量清单](manifest.json)、
[来源准备统计](preparation_summary.json)、[最新独立快照](latest_checkpoint.json)、
[测试](tests_final.log)、[进程记录](runtime/process.json)。
'''
    (HERE/'README.md').write_text(text)
    print('REPORT',progress['updated_at'],'processed',progress['attempted'],'independently_checked',checked['committed_prefix_checked'],flush=True)


if __name__=='__main__':main()
