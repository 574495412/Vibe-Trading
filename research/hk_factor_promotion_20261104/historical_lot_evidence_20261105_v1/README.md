# 港股历史每手股数：五份官方日期快照

从港交所直接下载五份通告原始PDF，均HTTP200，共1,798,702字节。
十只固定研究股票在五个日期的50项每手股数，全部与现有历史执行情景的取整
参数一致。原策略、账户、收益和当前交易规则文件均未改动。

| 通告 | 文件日期 | 附表生效日期 |
|---|---|---|
| [EQD/12/23](https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2023/EQD_12_23_e.pdf) | 2023-12-11 | 2024-01-02 |
| [EQD/02/25](https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2025/EQD_02_25_e.pdf) | 2025-02-28 | 2025-03-17 |
| [EQD/14/25](https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2025/EQD_14_25_e.pdf) | 2025-09-09 | 2025-09-19 |
| [EQD/20/25](https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2025/EQD_20_25_e.pdf) | 2025-12-10 | 2026-01-02 |
| [EQD/01/26](https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2026/EQD_01_26_e.pdf) | 2026-01-09 | 2026-01-19 |

这些是期权合约表，但表头明确给出合约股数和对应的标的现货手数。通过
“合约股数÷对应手数”取得标的每手股数；例如友邦1000股合约对应5手，即每手
200股。单手类别明确为一手标的，不把期权合约数量或窝轮交易单位当作现货手数。

| 现货代码 | 每手股数，五份均一致 |
|---|---:|
| 0001 | 500 |
| 0005 | 400 |
| 0388 | 100 |
| 0700 | 100 |
| 0939 | 1000 |
| 0941 | 500 |
| 1299 | 200 |
| 1398 | 1000 |
| 2318 | 500 |
| 3988 | 1000 |

这为现有手数假设提供了带日期的官方支持，**没有认证两个快照之间从未发生
变更，也不是逐交易日的完整证券主数据**。文件记载日期与本次实际下载时间分别
保存；没有把本次采集冒充过去已收到的资料。旧回放的“当前规则历史情景”标签
保持原样，不能因50项吻合自动获得样本外独立性或晋级。

优先检索了GitHub历史手数数据；找到的接口文档明确历史K线不返回手数，当前
报价中的手数字段不能替代历史主数据。因此本项采用交易所原件；搜索范围及
补充登记分别见 `registration.json`、`registration_supplement_v1.json`。

`capture_all.json` 包含五次实际请求/收取时刻、URL、HTTP状态、字节数和SHA。
`verification.json` 保存50条来源页码、合约股数、对应手数及推算结果；
`validation_receipt.json` 还确认原三市场评审绑定的262项文件未变。
五张原表行截图已实际查看，保存于本地 `pages/`。

提取过程保留失败：本机缺少pdftotext及fitz，改用已安装的pdfplumber/pypdfium2；
PDF空白分隔列和跨行公司名称曾导致两次严格拒绝，旧代码及失败原因保存于
`failed_parser_attempt*`。修正结构识别后才得到完整50项结果，没有用当前手数
填补解析失败。四份通告的中间结果另保留，最终以五份的 `verification.json` 为准。
