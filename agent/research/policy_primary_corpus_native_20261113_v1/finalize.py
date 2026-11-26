"""Package verified source evidence, with explicit incomplete economic scope."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib
import json

HERE=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def main():
    assert not (HERE/'evidence_manifest.json').exists(),'Preserve sealed evidence'
    d=read(HERE/'independent_verification.json');terminal=read(HERE/'runtime/terminal.json')
    assert d['attempted']==terminal['attempted']
    assert d['prior_actual_benches_read']==74 and d['prior_UNKNOWN_accounts_retained']==4
    assert '69 passed'in(HERE/'tests_header_stage.log').read_text()
    results=dict(d,status='verified_original_source_pilot_not_semantic_or_account_result',
                 new_dedicated_dividend_collection=0,new_dedicated_corporate_action_collection=0,
                 new_market_requests=0,orders=0,services_changed=False,goal_status='active_incomplete')
    save(HERE/'results.json',results)
    examples=[]
    selections=[('0001178913-23-003504','geopolitical_mentions','address_mention_not_geopolitical_event'),
                ('0000950103-23-014885','regulatory_mentions','conditional_merger_clearance_not_completed_regulatory_action'),
                ('0000009389-23-000043','regulatory_mentions','specific_additional_information_request_requires_event_review')]
    for accession,category,meaning in selections:
        directories=list((HERE/'runtime/corpus').glob('*__'+accession))
        assert len(directories)==1
        folder=directories[0];proof=read(folder/'admission.json');review=read(folder/'review_hits.json')
        hit=next(h for h in review['hits']if h['category']==category)
        examples.append(dict(accession=accession,document_sha256=proof['document_sha256'],
                             source_url=proof['source_url'],evidence=hit,quality_interpretation=meaning,
                             policy_association_admitted=False,sentiment_assigned=False))
    save(HERE/'source_quality_examples.json',dict(selection='Purposive source-quality examples,not prevalence estimate or economic sample',examples=examples))
    reason_rows='\n'.join('| '+k.replace('|','/')+' | '+str(v)+' |'for k,v in d['reasons'].items())
    categories='\n'.join('| '+k+' | '+str(v)+' |'for k,v in d['documents_by_keyword_category'].items())
    text=f'''# 宏观与新闻：系统取得一季度原始公司公告

本轮补齐政策新闻的原文来源环节：对原固定2022美国495股中，已缓存索引的
2023年第四季度全部308份Item8.01候选按日期／CIK／accession顺序处理。
这是公司“其他事件”来源类别的工程试验，不是完整新闻历史，也不是独立样本外。
此前已查看的两份NVIDIA公告包含在本季度中，不能将季度结果称为盲测。

| 检查项 | 实际数量 |
|---|---:|
| 固定季度候选／元数据可核验 | 308／298 |
| 实际处理／未处理 | {d['attempted']}／{d['unattempted']} |
| 原始正文及头部通过严格核验 | {d['original_source_ready']} |
| 通过核验的正文中同时含财报项 | {d['coearnings_among_source_ready']} |
| 复用已取得的成功来源文件 | {d['reused_successful_sources']} |
| 新HTTP请求 | {sum(d['new_HTTP_status_counts'].values())} |
| 关键词命中文档／命中片段 | {d['literal_hit_documents']}／{d['literal_hits']} |
| 新确认政策关系／因子分析／账户／bench | 0／0／0／0 |

新请求的实际HTTP状态计数：`{d['new_HTTP_status_counts']}`。
所有源字节保留成功／失败、URL、取得时间和哈希，并经原生source_archive
无损gzip存储；共校验{d['captured_or_reused_source_bytes']:,}个原始字节。
旧原文与回执没有改写。未成功响应不重试，不以别的URL或身份补成成功。

## 输入验证与未知

69项相关测试通过。原生`sec_policy_documents`在取得正文前先核对精确申报号、
唯一FILER CIK、原始8-K／8.01、文件名、申报日期和纽约接收时间。
独立审核另外读取SEC机器元数据注释，对{d['independently_checked_machine_headers']}个成功原文逐项核对，
并检查全部原始／压缩字节、精确文本偏移和范围内候选清单。

| 未知原因 | 份数 |
|---|---:|
{reason_rows}

不明确的联合申报身份、原有时间冲突、修订及未成功响应保持未知。
正文格式未被严格规则识别也保留原文和失败记录，不能称为没有相关事件。
接收时间加一小时是条件性处理假设；当前取得的历史档案不认证历史首次可得，
也不认证当年的语义处理时钟。原索引历史分块的日期／数量缺口仍未消失。

## 关键词不是政策冲击或情绪

| 文字类别 | 含该类别的正文数 |
|---|---:|
{categories}

类别可重叠。原始命中可能位于公司地址、前瞻性风险提示、其他申报项或通用
并购条件；没有命中也不能据此宣布没有政策事件。
例如SEDG的Israel命中在地址中，XOM的反垄断描述包含并购通用条件；
BALL则有具体的监管追加问询描述。三类信息不能统一赋予利空分数。
各原文证据保存在[source_quality_examples.json](source_quality_examples.json)。

已生成[逐文档复核清单](review_queue.json)，但尚未通过
`issuer_policy_news_at`完成全体明确公司关系、事件性质和限定说明的语义审核。
不能将普通提及传播至整个行业，也不能将未覆盖、未知或未审核值填成零情绪。
这一来源类别的混合正文可能顺带出现分配或公司行动；本轮没有专项采集、
结构化提取分红／公司行动数据，没有改动会计或执行规则。

## 对策略收益的影响

本轮没有新资金账户、因子分析或bench，CAGR／最大回撤均不可用。
只读复核原有320个文件哈希、74条实际SQLite初始bench和4个UNKNOWN账户，
所有相关研究克隆保持禁用；这些包含重复基准和对照，不是74个独立策略。

原2023-04-03至2026-09-30、USD10,000、固定495股、整数股无杠杆现金账户、
原成本／双倍成本及全部现金分红排除口径保持不变。标准成本日历年化：
原基准34.40%／回撤19.98%，FOMC规则35.21%／19.94%。
既有失败与UNKNOWN没有改写；年化至少50%、回撤不超过25%的目标尚未达到。

下一步先完成本类原文的公司关系审核与更长历史覆盖，再冻结增量信号及同可用性
对照。个股因子走Registry／factor_analysis，组合和仓位走支持的SignalEngine、
hypothesis/configuration/实际backtest/link/SQLite bench链。不能拿本季度输入
或绿色测试替代原完整账户窗口的收益证据。公布前一致预期快照仍为独立数据缺口。

证据：[冻结协议](protocol.json)、[逐条源清单](manifest.json)、
[独立核验](independent_verification.json)、[既有账户读回](prior_evidence_readback.json)、
[结果](results.json)、[测试](tests_header_stage.log)。
本轮没有市场行情请求、订单、部署或运行服务变更。
'''
    (HERE/'README.md').write_text(text)
    files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and'__pycache__'not in p.parts and p.name!='evidence_manifest.json'}
    total=sum(Path(p).stat().st_size for p in files)
    assert total<64*1024**2
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
                                          files_count=len(files),bytes=total,goal_complete=False))
    assert all(sha(p)==h for p,h in files.items())
    print('SEALED',len(files),total,flush=True)


if __name__=='__main__':main()
