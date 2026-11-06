# 命令、版本与失败记录

执行环境：项目根目录 `/Users/chrise/GitHub/Vibe-Trading`，`.venv/bin/python` 3.11.14；开始提交 `6c7113ec`。研究日期2026-11-06（Asia/Shanghai）；JSON使用UTC，2026-11-05T16:xx对应北京时间11月6日凌晨，不是日期冲突。

## 来源与旧证据

- 五份指定研究README、相关宽基/现金流/执行诊断先读；22份本机证据哈希见 `gap_evidence.json`，七个上游固定commit、42份源码/许可/测试见 `source_manifest.json`。
- GitHub API批量metadata遇403；切换官方 `git ls-remote` 与固定commit raw文件。五个404尝试保留在来源清单，未将失败文本当源码。
- 本机shell无通用 `python`命令；后续统一项目`.venv/bin/python`，未替换环境。
- 任务期间共享仓库HEAD出现`31f0253a`，只提交本目录最初三份文档；本任务执行者与三个协作代理均未执行该commit。本轮不回退该共享提交，后续研究文件保留在工作区，不执行推送。
- 新增原始账户、数据与下载缓存留本机，只有源代码、协议和脱敏摘要列入目录内Git白名单。不执行`git add -A`，不读取/复制凭据到研究输出。

## 原生执行回归

初次直接调用pytest收集旧研究相对导入失败，未执行出错误的回测结果。随后用项目所需`--import-mode=importlib`运行同一组测试，24项通过，socket禁用。未改旧测试或源文件。

```sh
.venv/bin/python -m pytest -q --import-mode=importlib --disable-socket \
  agent/tests/test_longbridge_etf_paper.py \
  agent/research/etf_return_priority_validation_20261105_v1/test_native_adapter.py \
  agent/research/etf_return_priority_validation_20261105_v1/test_forward.py
```

这覆盖既有模拟环境保护、隔离额度、手续费、结算、重复事件、落盘重启、月末决策、分红/单位与来源适配行为；不宣称是新B0/R1的券商执行验收。测试里的通知请求为mock，没有发送真实新通知。

## 首批、独立诊断与压力

首批运行命令与精确参数见 `baseline_report.md`（由复现程序交付）。`baseline_protocol.json`在新经济运行前独占创建，输入和许可证哈希固定。主文档初稿分块与机器协议不一致，统一采用机器已冻结的2015–2018/2019–2022/2023–2026年9月，未根据结果移动窗口。

```sh
.venv/bin/python agent/research/return_risk_rd_20261106_v1/risk_stress.py \
  --output /tmp/vibe-risk-stress-reproduction.json
.venv/bin/python agent/research/return_risk_rd_20261106_v1/analyze_results.py \
  --results agent/research/return_risk_rd_20261106_v1/results_v1 \
  --output /tmp/vibe-metrics-reproduction.json
```

输出必须不存在；重复运行换新名字。已生成 `risk_stress.json`、`metrics_diagnostics.json`。压力是条件算术，不是历史收益；指标程序从账本独立计算波动、最差月、回撤恢复、现金结算占用和21日块bootstrap，无调参或选择。

首批发现继承模型的卖费先用已结算现金支付规则会限制清仓。该问题未静默修复原32账户；另立单一“卖费从卖款扣除”事后执行敏感性和新目录，所有候选与控制均保持原窗口和信号。是否改变失败结论以补充报告为准，不冒称这种费用模型已经由券商历史回执认证。

补充已完成，两个新候选在32个补充账户的对应情景下仍全部失败。新增6项基线/敏感性行为检查通过；独立审查使用不同实现复算指标、目标、容量、现金、已成交和零成交订单，见`review.md`。

## 官方接口复用

`register_official.py`将官方研究工具写入独立runtime。v1因守卫发现依赖urllib3导入中的IPv6本地bind探测而记录失败，部分登记和failure完整保留；socket在bind前已被拒绝，无连接。v2保持全部socket阻断，仅分类这项已知依赖探测，成功登记两个rejected候选并读回，引用原版和敏感性结果，0个bench。没有写入在跑Web runtime、没有伪造引擎回测成功。详见`OFFICIAL_REGISTRATION.md`。

## 复现边界

本机封存数据有哈希可验，公开来源有固定URL；新checkout未包含本机被忽略的下载数据和完整压缩账本，必须先恢复同哈希数据才能复跑。不能把“本机离线可重复”写成“一条命令任意电脑无数据可运行”。所有新规则均无真实订单授权，原运行发布不变。

最终验收汇总第一次把`existing_files_modified_by_audit`的整数0用`is False`比较，类型断言失败、未写出验收文件；改为与0比较。只修汇总字段类型，不改变任何账户或审计结果。
