# SEC FTD 精确文本对照：2005 信号候选

**POST_HOC_NOT_ADMITTED。** 在已知候选和其他比较结果之后，按
[预先固定的目标与方法](SEC_FTD_2005_IDENTITY_PROTOCOL.md)，将此前
713 条候选标签×月份记录的候选代码与下一交易日，分别对照 SEC 的代码和
结算日期。数据单位是标签×月份，不能当作证券数量；未计算因子或账户收益。

| 信号日 | 同代码、同结算日一行且 CUSIP 文本长 9 | 无精确匹配 | 总数 |
|---|---:|---:|---:|
| 2005-01-31 | 15 | 47 | 62 |
| 2005-02-28 | 8 | 51 | 59 |
| 2005-03-31 | 16 | 38 | 54 |
| 2005-04-29 | 15 | 43 | 58 |
| 2005-05-31 | 19 | 64 | 83 |
| 2005-06-30 | 13 | 46 | 59 |
| 2005-07-29 | 17 | 45 | 62 |
| 2005-08-31 | 13 | 43 | 56 |
| 2005-09-30 | 14 | 39 | 53 |
| 2005-10-31 | 15 | 43 | 58 |
| 2005-11-30 | 9 | 42 | 51 |
| 2005-12-30 | 8 | 50 | 58 |
| **合计** | **162** | **551** | **713** |

另外两类——单行但 CUSIP 缺失或长度不是 9、多行——均为 0。九字符只说明
文本长度，没有验证校验位、分配、股份类别或与两套行情的对应。相同代码
也不证明供应商行情对应同一证券。162 不是 162 只证券、有效永久标识或
恢复的价格；不能据此筛选候选、填补开盘价或认定可以成交。

[SEC 官方说明](https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data)
指出，2008-09-16 前只有当日未交收余额达到 10,000 股的证券才进入文件。
因此 551 条无匹配并不表示退市、缺行情、没有未交收或没有证券。SEC 的
价格列是结算日期的前一日收盘价，不是结算日开盘价；本次没有使用该列。
2005 年文件的**实际首次公开时间和修订历史未知**，不能把结算日期或
当前下载的 Last-Modified 当作历史信号当时的 `known_at`。

## 历史公开时间的额外线索

两份 2007 年原件为上述限制提供上下文，但都不能为本次每条 2005 年记录
确定最早可得时间：

1. [Fairfax Financial 2007-05-22 向 SEC 提交的评论信](https://www.sec.gov/comments/s7-12-06/s71206-1020.pdf)
   是**市场参与者的陈述，不是 SEC 对事实的独立认定**。其称曾就自身和子公司
   两只证券的未交收数据提出多次 FOIA 请求，处理耗时数周或数月，而且收到的
   某些日期数据不完整。该信反映其自身请求经历，不能推断所有证券或所有
   请求的公开时间。
2. [2007-07-20 国会记录中的附件二，SEC 工作人员 2007-07-13 备忘录](https://www.govinfo.gov/link/crec/153/S/9647)
   记载工作人员称 SEC 正考虑是否在网站发布汇总未交收数据，且可能延迟发布。
   备忘录明确注明**未经委员会批准，也不一定代表委员会观点**；它不是对
   2005 年各条数据发布时刻的认证，也不能排除个别 FOIA 受领人更早获得资料。

上述历史材料未改变匹配、分类或筛选规则。即便某条记录后来可公开取得，
仍不能倒推它在 2005 年对应信号收盘时已为策略所知。

## 来源、完整性与复现

五份文件均通过 SEC 官方链接取得：2005 年四个季度及 2006 年第一季度。
2006 Q1 用于 2005-12-30 信号的下一个交易日。当前副本的 15 个每月成员
共 **785,392 行**；记录数与数量 trailer 逐月核对。五个 ZIP 的 SHA-256、
输入哈希、各月统计见[机器收据](SEC_FTD_2005_IDENTITY_RECEIPT.json)；
下载时间、HTTP 200 和 Last-Modified 保存在 Git 忽略目录。五份文件当前
Last-Modified 均为 2020-12-19，不能证明当年公布时点或历史版本。

最初严格按六列读取失败；结构检查发现 15 个月各有两条 trailer，2005 Q1
有 18 条七字段记录。没有先查看目标匹配结果，就固定了
[解析补充规则](SEC_FTD_2005_PARSER_ADDENDUM.md)，其余异常仍停止处理。
完整原文件和逐目标分类仅保存在忽略目录；本报告和公开收据不包含原始
CUSIP 或 SEC 价格。数据.gov 标注公开访问并不自动决定 CUSIP 等第三方
标识的再分发权限。

以下命令复算并独立检查；第二个脚本对每个标签×月份逐项对照，不导入
第一个脚本的解析或分类实现：

```sh
tmpdir=$(mktemp -d)
PYTHONPATH=agent python agent/research/high_quality_factors/sec_ftd_2005_identity_audit.py "$tmpdir/pairs.json" "$tmpdir/receipt.json"
cmp "$tmpdir/pairs.json" agent/research/high_quality_factors/data/sec_ftd_2005_identity/pairs.json
cmp "$tmpdir/receipt.json" agent/research/high_quality_factors/SEC_FTD_2005_IDENTITY_RECEIPT.json
PYTHONPATH=agent python agent/research/high_quality_factors/sec_ftd_2005_identity_crosscheck.py
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_sec_ftd_2005_identity_audit.py -q --import-mode=importlib
```

原始和逐目标分类收据已逐字节复现；独立逐项重算 713 条结果一致，
合成解析与拒绝错误 trailer 测试 6 项通过。数据准入、真实账户回放和
因子经济质量仍为 UNKNOWN。
