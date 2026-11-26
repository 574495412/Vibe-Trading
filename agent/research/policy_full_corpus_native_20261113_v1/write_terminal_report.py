"""Report audited source-attempt completion without asserting news/strategy completeness."""
from pathlib import Path
import hashlib,json

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    audit=read(HERE/'terminal_audit.json');terminal=read(HERE/'runtime/terminal.json')
    assert sha(audit['terminal_path'])==audit['terminal_sha256']
    assert terminal['status']=='complete'and terminal['unattempted']==0
    assert audit['source_lineage_conflicts']==[]and audit['partial_union_matching_source_rows']==3359
    text=f'''# 政策新闻：计划内来源采集已完成，语义与收益验证未完成

原始采集进程PID68046于`{terminal['completed_at']}`自然完成，终态为complete，
无停止原因、无未尝试记录。独立终态审计观察到原进程已不存在，并核对全部6,229条
结果及最终原生来源检查点。没有重启、追加重试或替换旧失败。

| 终态来源统计 | 数量 |
|---|---:|
| 计划内发行人记录／已完成结果 | 6,229／6,229 |
| 全局唯一申报号 | 6,228 |
| 原文可进入语义复核 | 5,861 |
| 保持未知 | 368 |
| 新HTTP请求／唯一新请求URL | 10,827／10,827 |
| 新请求200／503 | 10,793／34 |
| 成功来源回执复用次数 | 994 |
| 可用联合申报原文／已准入联合申报头部 | 576／581 |
| 原始捕获字节，含复用 | 307,656,959 |
| 重验的关闭来源文件 | {audit['closed_source_files_revalidated']:,} |

所有新请求URL均只出现一次，没有重新请求冻结目录中5个既有失败URL。
回执复用次数不等于唯一URL数；有5个联合申报头部准入后原文未成功准入，
不能将581个头部全部算为可用文档。原始字节已无损归档，压缩目录体积与原始
字节总量口径不同。原生客户端的串行／至少一秒间隔、2MiB上限、403／429停止
约束及相关80项测试保留；回执时间不用于声称网络延迟或历史first-seen。

368条未知包含296条原有元数据问题和72条其他来源／格式／网络问题。
所有503、连接／TLS失败、修订缺少版本链、日期冲突及正文缺失继续保持未知。
完整原因见[终态记录](runtime/terminal.json)，没有以零值或其他路线替代。

## 采集完成的准确范围

固定2022美国495股，来源日期2022-01-01至2026-09-30，枚举既有SEC Item8.01
索引得到6,229条CIK＋申报号记录。共享申报0001109357-22-000003同时属于EXC
和CEG，保留两条发行人关系，不覆盖其一，也不算成两个独立新闻冲击。
完整枚举此清单不认证完整SEC、媒体或原账户窗口新闻覆盖：旧历史索引分块的
日期／数量缺口、外链附件、非申报事件及公司关系不确定性仍在。

原生SEC头部／正文模块为0.1.18上的本地扩展，Git版本
915f2713e2d5476a26663c69f32c5a9a1d4bea64。终态沿完整检查点哈希链重验关闭文件，
之前的机器接收时钟、精确FILER／CIK、原文／gzip字节及目标绑定核验覆盖全部结果。
联合申报不认证目标是正文唯一主体，也不自动确认政策关系。此前默认接口、
256份旧成功字节、36份联合申报及标题标点修复的核对与失败历史均保留。

## 语义覆盖仍不完整

5,861条可用来源中472条有字面命中；命中只是待复核线索，未命中也不等于无事件。
终态审计时，11个已封存选定范围共3,359条文档／股票行、242份语义复核，
逐条与新全量来源的内容SHA、URL、发布时间和建模可用时刻一致，未发现谱系冲突。
另有230条命中记录尚无既有复核；全部未复核和非命中语义范围继续保留。

上述242份复核及所选旧范围中的未知，不是全市场完整事件流或语义准确率认证。
参见[最新已封存部分语义输入](../policy_semantic_2025q1_native_20261114_v1/README.md)。
公司、产品、政策／私人诉讼、未来条件、旧案回顾与来源时钟仍需准确绑定。
没有自动情绪分数，历史接收后一小时处理仅是反事实模型，不证明当时处理能力。

## 未增加策略收益证据

本采集任务新增Registry、factor_analysis、资金账户、bench及订单均为0。
来源工程完成不是因子通过、原生账户收益、独立样本外验证或部署批准。
原USD10,000／2023-04-03至2026-09-30／固定495股／整数股无杠杆现金、
原结算及成本／双倍成本／全部现金分红排除口径不变。
34.40%年化／19.98%回撤基准及全部失败保留，50%／25%目标仍未达到。
后续有效信号仍须走Registry／factor_analysis，再走支持的SignalEngine／hypothesis／
config／实际backtest／link／SQLite bench链。没有新增专项分红公司行动采集、
订单、部署或运行服务变更。

历史进行中报告及原报告器备份在[historical_progress_reports](historical_progress_reports)。
write_report现可识别本终态并转入本报告器，不会再把已结束的任务写成仍在运行。
封存后若需修改报告，须保留版本，不能覆盖封存字节。

证据：[终态](runtime/terminal.json)、[终态独立核对](terminal_audit.json)、
[最终原生检查点](latest_checkpoint.json)、[原始计划](manifest.json)、
[完整封存清单](terminal_evidence_manifest.json)。
'''
    (HERE/'README.md').write_text(text)
    print('AUDITED_TERMINAL_REPORT_WRITTEN',terminal['attempted'],audit['source_ready_records'],flush=True)


if __name__=='__main__':main()
