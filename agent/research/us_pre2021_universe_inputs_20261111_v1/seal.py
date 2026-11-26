"""Seal candidate universe and price sources without granting account admission."""
from pathlib import Path

from prepare_universe import HERE, read, save, sha


def main():
    coverage = read(HERE / "coverage.json")
    validation = read(HERE / "source_validation.json")
    yahoo, longbridge = (read(HERE / name) for name in ("price_acquisition.json", "longbridge_acquisition.json"))
    assert coverage["snapshot_securities"] == 505
    assert validation["total_new_candidate_symbols"] == 25 and validation["remaining_old_label_gaps"] == 26
    assert not yahoo["unattempted"] and not longbridge["unattempted"]
    invalid = sum(len(r["native_ohlc_invalid_dates"]) for r in validation["validations"])
    assert invalid == 6
    original = read(HERE / "source_receipt.json")
    change = read(HERE / "index_change_source.json")
    lines = ["# 2021年之前的美股历史股票池来源", "",
        "为替代早期回放中使用的2022年形成群体，取得2020-12-05原始Git成分表，"
        "505只证券、原代码、公司名、行业与CIK线索完整保留。"
        "该表缺少随后发生的Tesla纳入，按指数提供商2020-12-11公告补入TSLA、移出AIV，"
        "生效日2020-12-21。修复后的505个证券代码与后来重建的2020年末历史表完全一致。", "",
        "后来的同仓库历史表只是对照，未将它的2026年版本时间假装成2020年发布时间。"
        "Git提交时钟也不是指数公司的独立分发认证。"
        "TSLA的原始纳入公告没有CIK，该字段继续未知；未借用2022年资料填成事前已知身份。", "",
        "## 实际新增数据", "",
        "505个成员中454个旧代码在既有价格面板中有同名线索，51个缺少直接可复用的旧代码序列。"
        "本轮逐个请求这些旧代码；原生Yahoo客户端补到19个候选，"
        "既有只读行情配置的原生LongbridgeLoader另补6个：HBI、INFO、KSU、LB、LEG、TWTR。"
        "总计25个新增候选序列，另有26个代码尚缺直接历史数据。未把不可得证券删除或用当前赢家替换。", "",
        "窗口2019-01-01～2022-12-31。Yahoo和Longbridge各有一份AAPL控制，"
        "共27个实际取得的数据框逐个检查日期、数值与原生OHLC规则。"
        "原始Yahoo JSON、元数据、拆股与分红字段单独保留；其原生标准化输出为复权价。"
        "Longbridge的NoAdjust结果另存，未与Yahoo或旧面板混接。"
        "未创建TradeContext、下单、复制或修改凭据。", "",
        "原生OHLC检查识别6根异常柱：UA于2021-05-05；HBI和LEG各在2020-11-18、2021-05-05；"
        "LB于2021-05-05。检查只在脱离原文的副本上运行，原始响应和CSV均保留。"
        "INFO、KSU、LB、TWTR序列提前结束的原因仍须逐项按法律身份、改名／并购及实际交易时间确认；"
        "没有用平盘、零价格或末价前填补尾部。", "",
        "同CIK的旧／新代码只列为线索，不视为股份类别和单位延续已认证。"
        "五组共享CIK的多代码证券也单独保留，尚未据此确定交易资格。"
        "价格接口可返回历史，不证明永久身份、原始股份单位、公司行动、付款或容量合同齐备。", "",
        "本阶段完成的是来源收集、成员对照和候选价格检查；策略账户准入仍为0，新增收益回测为0。"
        "下一步需要补26个旧代码／合法承继线索，解决6根异常柱，核对新增证券身份与行动，"
        "再进入Registry、factor_analysis与原生策略账户。旧的生存条件回放保持原样。", "",
        f"[2020年原始Git表]({original['url']}) · [指数提供商变更公告]({change['url']}) · "
        "[成员与缺口](coverage.json) · [原始／标准化价格获取](price_acquisition.json) · "
        "[补充行情](longbridge_acquisition.json) · [原生数据检查](source_validation.json) · [封存](completion.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    files = set(HERE.glob("*.py")) | set(HERE.glob("*.md")) | set(HERE.glob("*.json")) | set(HERE.glob("*.csv")) | set(HERE.glob("*.log"))
    files.discard(HERE / "completion.json")
    files.discard(HERE / "seal.log")
    for stage in ("sources", "prices_v1", "longbridge_v1"):
        files.update((HERE / "runtime" / stage).glob("*"))
    hashes = {str(p.relative_to(HERE)):sha(p) for p in sorted(files) if p.is_file()}
    save("completion.json",dict(source_intake_stage_complete=True, strategy_input_ready=False,
        broader_goal_complete=False, snapshot_securities=505, newly_captured_old_symbols=25,
        remaining_old_label_gaps=26, native_ohlc_invalid_bars=6, admitted_strategy_inputs=0,
        new_backtests=0, orders_submitted=0, services_changed=0, independent_oos=False, sha256=hashes))
    assert all(sha(HERE/name)==checksum for name,checksum in hashes.items())
    print("SEALED_PRE2021_SOURCES",len(hashes),flush=True)


if __name__ == "__main__":
    main()
