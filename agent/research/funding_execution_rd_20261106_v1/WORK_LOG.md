# 第三阶段工作记录

1. 重新核对当前工作树与第二阶段23项封存文件。已有其他未提交研究及快照保持原样；本阶段仅新增独立目录。
2. 冻结唯一候选、四项单独反事实、全部10组合、两成本和两权益假设；240情景。先写规则和代码、通过4项行为测试，再写不可覆盖的protocol.json；没有新增资金方案结果时冻结。
3. 单次运行全部240情景，216全期、24部分前缀。候选全体等权遇MRO，其他等权遇PARA。未变更数据、选股或删除失败公司，也未做修订后收益重跑。
4. 独立核验器首次读取原始ticker成交量时在BRK.B失败，保存verify_accounts_attempt1.py、日志及已生成账本；改为使用冻结名义价格表的package_label关联原始量，未修改收益引擎、数据或结果。六个模式随后全部通过现金、持仓、目标和订单核验。
5. 按事前四情景改善条件判定EQ 0/4、EQ/M12 3/4、M12 0/4，没有通过者；不启用新因子阶段。分析包括所有对照，不隐去QUAL/MTUM控制的小幅正增量。
6. 单项反事实揭示持仓提升不能普遍改善回报；零成本也未使三因子超过同口径SPY。首日账本定位到比例缩量后整股取整的离散跳跃，没有据此再试其他算法。
7. 通过官方CreateHypothesis、SdmRegister、LinkBacktest接口在隔离目录登记1项rejected方案，读回确认。所有外连、子进程及目录外写入被登记进程禁止；仅记录一次被拦截的urllib3本地IPv6探测，不是服务访问。
8. 汇总独立核验、可视图、来源清单与逐要求验收；只读核对在跑长桥发布和状态。未启动账户、未下单、未提交或推送。

## 复现

从仓库根目录执行，必须具备本机既有原始输入。冻结协议和已有输出都拒绝覆盖。首次冻结前运行测试；后续复现直接使用已冻结协议与新输出目录。重放时仍逐项核对98项代码/数据依赖哈希。

```sh
.venv/bin/python -m pytest -q --import-mode=importlib --disable-socket agent/research/funding_execution_rd_20261106_v1/test_execution.py
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/run.py --freeze
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/run.py --output /tmp/vibe-funding-reproduction-new
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/verify_accounts.py --results /tmp/vibe-funding-reproduction-new/baseline
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/verify_accounts.py --results /tmp/vibe-funding-reproduction-new/tracking_rounding
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/verify_accounts.py --results /tmp/vibe-funding-reproduction-new/instant_sales_cf
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/verify_accounts.py --results /tmp/vibe-funding-reproduction-new/reissue_day_cf
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/verify_accounts.py --results /tmp/vibe-funding-reproduction-new/zero_cost_cf
.venv/bin/python agent/research/funding_execution_rd_20261106_v1/verify_accounts.py --results /tmp/vibe-funding-reproduction-new/instant_distributions_cf
```

`analyze.py`固定读取本阶段`runs/v1`，摘要已存在时拒绝覆盖。`plot_results.py`从摘要绘图；图已人工查看，无裁切/重叠。生成时间及校验值记录在各封条中。若改变任何冻结代码，应另立版本，不改协议哈希掩盖变更。

## 完成与未通过的区别

阶段交付完整，因子资金方案淘汰。全体等权控制的数据缺口、独立原生执行、真正新的样本外和未来盈利都没有完成，也没有声称完成。缺少这些证据会阻止准入，但不阻止在候选已明确违反事前收益改善条件时结束并封存负结果。
