"""Seal completed data work without promoting it to factor/account evidence."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    admission = read(HERE / 'admission.json')
    for path, digest in admission['files'].items():
        assert sha(path) == digest, path
    assert admission['windows'] == 90 and admission['metadata_status'] == 'complete_current_search_metadata'
    tests = read(HERE / 'runtime/tests_v2/receipt.json')
    assert tests['observed_exit_code'] == 0 and tests['new_data_tests'] == 34
    # The test receipt freezes implementation/test bytes. Research audit/report
    # scripts can evolve after the tests; they are checked by this seal instead.
    for path, digest in tests['files'].items():
        if '/loaders/' in path or '/tests/test_' in path:
            assert sha(path) == digest, path
    prior = HERE.parent / 'multifactor_validation_20261111_v1'
    for path, digest in read(prior / 'completion.json')['files'].items():
        assert sha(path) == digest, path
    table = ['| 股票 | 披露条数 | 可用月末事件窗口 |', '|---|---:|---:|']
    for symbol, counts in admission['per_symbol_year'].items():
        table.append(f"| {symbol} | {sum(counts.values()):,} | {admission['per_stock_admitted'].get(symbol, 0)} |")
    text = f'''# 港股披露补数与时间窗口准入

**十股2018-01-01至2026-09-30的90个英文公开检索分区已补齐，共{admission['records']:,}条披露元数据。** 这是完成的输入准备与覆盖审计；港股事件因子有效性及组合账户尚未完成，不把数据收集计为策略盈利验证。

## 补数与核验

通过本地原生扩展 `backtest.loaders.hkex_filings.HKEXFilingsClient` 读取[港交所公开检索](https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=en)的正常表单和JSON。固定HTTP身份、单线程、至少一秒请求间隔、30秒超时；拒绝或非JSON停止，没有代理／身份轮换、挑战处理、远程代码执行或自动重试。参考客户端的固定提交及MIT许可沿用[前批来源研究](../multifactor_validation_20261111_v1/source_study.md)，本地实现保留独立测试与源码归档。

每个年度分区核对股票代码及当前搜索ID、分钟级发布时间、累计分页前缀、NEWS_ID／语言唯一性、行／页总数与明确终止标志；独立脚本再从原始字节核对全部{admission['records']:,}条和{admission['cumulative_pages_checked']}页。包含多柜台代码的同一记录保留原代码列表，不按相同发布时间合并不同公告。年份窗口互不重叠，末年只到9月30日。

{chr(10).join(table)}

原始响应和解析结果在本地ignored runtime，清单保留SHA-256。英文元数据覆盖不代表已读取公告全文、双语全覆盖、全港股票池或退市历史完整性。

## 事件时钟与价格窗口

用官方精确类别 Final Results、Interim Results、Quarterly Results 识别{admission['earnings_classified_records']}条结果披露，不凭标题猜测。发布时间按DD/MM/YYYY HH:MM、Asia/Hong_Kong解析并转换UTC。声明的可用性为公布加一小时，是研究假设；保留所有当前标签，取消／修订发生的历史时钟仍未知。

原生 `backtest.loaders.filing_windows.admitted_filing_windows` 只准入时钟与端点，不算因子或收益。沿用美股参考的**四个完成收盘价、三个收盘到收盘区间**约定，不能称四个完整收益区间。最新事件必须已完成该窗口且公布可用性不超过90天；新公告窗口尚未完成时仍可使用此前已完成事件。月末决策加15分钟收盘价最终化缓冲，未来执行必须是下一交易日。

69个月末决策（2020-12-31至2026-08-31）共核对{admission['clock_checks']}个事件时钟，其中{admission['price_admitted_decision_windows']}个通过股票及2800.HK四个正有限因果特征价、同一非负公司行动分段检查，{admission['price_unknown_windows']}个保留UNKNOWN。价格特征沿用已核对散列的176笔分红时钟与现金再投资输入；这是特征覆盖，执行仍须原始名义报价、整手、资金及公司行动账户。

安装的exchange_calendars {admission['exchange_calendars_version']}较冻结行情多出两天：2023-09-01和09-08。[台风全日停市公告](https://www.hkex.com.hk/News/Market-Communications/2023/2309012news?sc_lang=en)和[黑雨／极端情况全日停市公告](https://www.hkex.com.hk/News/Market-Communications/2023/2309083news?sc_lang=en)分别确认剔除依据。剔除后2,152个日历标签与冻结特征一致，没有一般性地把缺失报价当假日。日历截断及未来公告不能改变过去已准入端点。

## 研究状态与下一项验收

新增数据／时间合同34项测试通过，与既有原生统计检查合计134项。可运行加载器不等于因子有效，端点完整不等于股票身份沿革、历史发布版本或取消时钟已认证。

尚需通过Registry支持及metadata扩展、factor_analysis与分组收益、冻结的多因子SignalEngine、原生hypothesis/config/backtest/link/实际bench，并独立核对目标、成交、现金和NAV。假设和12个账户计划已预先写在[下一阶段计划](NEXT_RESEARCH.md)。`native_hk_event_factor_ready=false`，本批账户数为0，港美股总目标仍未完成；不发布收益数字或晋级结论。

此前美股三因子参考的标准／压力历史净年化40.08%／37.72%、最大回撤23.45%／23.54%保持原记录。强ETF配对统计未确认稳健超额，见[完整验证报告](../multifactor_validation_20261111_v1/README.md)。本批未修改其信号、权重、数据、账户或统计结果。原始五方向的补数与失败结论见[GitHub研究](../github_candidates_data_20261110_v2/README.md)，其中原版秒线／限价突破和订单簿仍有数据与原生撮合缺口。

## 复现

`collect.py` 为真实网络收集，当前固定collection_v1不可覆盖；重采集应明确使用新目录，来源变化保留新旧字节。`audit.py` 读取完整收集后做独立核验与时钟准入，`report.py` 封存散列。本报告不触发交易、模拟盘、部署或运行服务变更。

[收集协议](protocol.json) · [准入协议](admission_protocol.json) · [收集摘要](collection_summary.json) · [覆盖与证据散列](admission.json) · [封存](completion.json)
'''
    (HERE / 'README.md').write_text(text)
    files = [*HERE.glob('*.py'), *HERE.glob('*.json'), HERE / 'README.md', HERE / 'NEXT_RESEARCH.md',
             HERE / 'runtime/tests_v2/receipt.json', HERE / 'runtime/tests_v2/pytest.log',
             ROOT / 'agent/backtest/loaders/hkex_filings.py', ROOT / 'agent/backtest/loaders/filing_windows.py',
             ROOT / 'agent/tests/test_hkex_filings.py', ROOT / 'agent/tests/test_filing_windows.py',
             ROOT / 'agent/src/skills/factor-research/SKILL.md']
    files = [p for p in files if p.name != 'completion.json']
    payload = {'phase': 'data_preparation_and_clock_audit_complete',
               'metadata_windows': 90, 'metadata_records': admission['records'],
               'native_new_tests_passed': 34, 'related_tests_passed': 134,
               'native_hk_event_factor_ready': False, 'account_backtests': 0,
               'historical_vintage_certified': False, 'historical_revision_clocks_certified': False,
               'broader_goal_complete': False, 'orders_submitted': 0, 'services_changed': 0,
               'files': {str(p.resolve()): sha(p) for p in files}}
    (HERE / 'completion.json').write_text(json.dumps(payload, indent=2) + '\n')
    print('DATA_REPORT_SEALED', admission['records'], len(files), flush=True)


if __name__ == '__main__':
    main()
