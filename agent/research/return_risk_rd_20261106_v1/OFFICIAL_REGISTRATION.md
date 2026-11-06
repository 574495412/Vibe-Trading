# 官方研究接口隔离登记

本阶段已经通过当前工程的 `CreateHypothesisTool`、`SdmRegisterTool`、`LinkBacktestTool` 登记 B0（LEAN EMA15/30 日频适配）和 R1（MTUM 波动缩放）的负结果，并读回核对。两个 hypothesis 为 `rejected`；两个 strategy 的 `validation_status=rejected`。SDM 的 `artifact_status=created` 只是新登记状态，其 schema 不把研究否决放在这一字段。没有填写虚构的审批人、独立验证人或批准日期。

登记引用原始 32 个账户及另列的 32 个卖出费用敏感性账户；后者没有计为新候选。两项候选在两档成本、两档本金及该敏感性下均未通过经济筛选。全部 `paper_admission=false`、`orders_enabled=false`。读回确认没有创建任何 bench 记录，没有将外部 ETF 账本结果伪装为官方 CryptoEngine 或 LEAN runtime 成功。

公开脱敏结果见 [official_registration_summary.json](official_registration_summary.json)。完整工具回执、来源哈希、隔离 SQLite/JSON、Markdown 镜像及复制证据保存在本机 `official_registration_v2/`；整个生成目录忽略，不进入 Git。Web 和正在运行的券商模拟使用的 runtime 没有更改，因此此次登记不会自动出现在当前 Web 的共享研究目录。

## 隔离与保留失败

所有官方 storage 环境变量在导入前指向新输出目录。脚本禁止目录外写入、SQLite 连接到外部路径、子进程及全部 socket 操作；先用无实际 I/O 的审计事件验证 socket/越界写入守卫，再调用登记 API。工具参数按当前官方 schema 检查，最终从官方 registry/store 读回状态和空 bench 历史。

第一次 `official_registration_v1/` 已生成两个隔离的 rejected 记录，但完成检查把一次被阻断的 `socket.bind` 记为异常而失败；失败和部分回执保留。定位到 `urllib3.util.connection._has_ipv6('::1')` 的导入时本地 IPv6 能力探测。第二版仍在 bind 前拒绝它，仅将精确匹配的被阻断探测分类记录；未知 socket 操作仍导致失败。没有放行 socket、外网、LLM、券商或通知。v1 与 v2 是两个隔离尝试，不合并、不计为四个新候选。

## 重复运行

在项目根目录执行，输出必须是一个尚不存在的路径：

```sh
.venv/bin/python -B agent/research/return_risk_rd_20261106_v1/register_official.py \
  --output agent/research/return_risk_rd_20261106_v1/official_registration_v3
```

脚本只登记已有冻结结果，不重新运行金融实验。现有目录会直接拒绝，防止覆盖失败或成功证据。公开摘要只对应 v2 的实际回执；新增运行须另保留回执，不覆盖此摘要。
