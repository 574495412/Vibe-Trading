# FINSABER V2 2005 缺失开盘标签诊断

**NOT_ADMITTED；没有计算因子或账户收益。** 将既有的 1,579 个缺失
下一交易日开盘价的标签×日期，按[预先写定的诊断协议](FINSABER_2005_GAP_PROTOCOL.md)
对照 FINSABER V2 2005/2006 行情分片，只按代码原文和下一交易日期匹配。
该比较发生在原始缺口及其他对照结果已知之后，不能当成盲测。

| 分类 | 标签×日期数 |
|---|---:|
| 没有完全相同代码和日期的行 | 1,577 |
| 有一行且 `open` 有限、为正 | 2 |
| 匹配多行 | 0 |
| 有一行但 `open` 无效 | 0 |

两条正数观察分别是 `AVP`、`BMS`，日期都是 2005-06-01。结果不能
解释 1,577 条无匹配究竟来自覆盖缺失、代码格式、不同证券或其他原因。
这些数量不是证券数，也不是已恢复价格数。记录仅包含文本、日期和分类，
不公开供应商价格，详见[完整收据](FINSABER_2005_GAP_RECEIPT.json)。
对全部 1,579 条用独立 pandas merge/groupby 复算，四类总数一致。

`AVP` 已是先前分钟数据的线索，并非新的独立身份验证；两份资料可能
共享上游。代码一致不证明证券身份；CIK 是发行人而非证券标识。来源文档
没有证明该分片开盘价的可成交口径、调整历史或上游授权，分片也没有完整
公司行动、退市结算或成交能力信息。[FINSABER 原论文](https://arxiv.org/html/2505.07078v4#A1)
称其历史成分依据 fja05680/sp500，和已检查的其他成分来源可能相关；
不能假定它是独立的市场数据验证。以上两条观察不写回价格、信号或账户。

## 可复现性

固定 revision `68bb21ef1500591c6f81e0cb934bcf079e807e38`，先核对并保留
2005 与 2006 分片至 Git 忽略的 `data/finsaber_v2_68bb21/`。源文件各自的
字节数和 SHA-256、上游 1,579 条收据及协议哈希列于协议和机器收据。
运行：

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/finsaber_2005_gap_audit.py /tmp/finsaber-gap-receipt.json
cmp /tmp/finsaber-gap-receipt.json agent/research/high_quality_factors/FINSABER_2005_GAP_RECEIPT.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_finsaber_2005_gap_audit.py -q --import-mode=importlib
```

定向测试覆盖精确匹配、重复行、无效开盘价、无日期行、重复目标键及哈希
不一致；4 项通过。此来源不满足冻结的全美普通股数据合同，整体数据与
经济结论仍为 UNKNOWN。
