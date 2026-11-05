# Sharadar 第三方研究流水线：源码与获取方式核查

核查日：2026-11-03。结论：**第三方生成面板不可直接准入冻结的历史账户**；
这不是对 Sharadar 原始数据准确性、版权或整个产品的判定。本次只读取
[tenicho/data-cleaning 固定提交 `a34d6cfa3f5313bdb77c76a57d305382bc1c54dd`](https://github.com/tenicho/data-cleaning/tree/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd)
的公开代码与供应商公开说明，没有下载、读取或运行商业行情数据。

## 获取与权利

项目[忽略 `data/` 目录](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/.gitignore#L4-L6)，
[构建说明要求 Sharadar API key](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/README.md#L7-L19)。
所谓约 952 MB 是作者所述的认证供应商下载，不是此 GitHub 仓库提供的面板下载；
未找到该仓库根目录 LICENSE。即使有代码许可也不能据此推断行情数据可转发。
[供应商价格表](https://sharadar.com/subscribe)列出个人版完整历史价格档位及其所含表；
[个人许可](https://sharadar.com/terms)对个人、组织使用、数据分享及服务评估披露
有不同限制，具体用途需按取得数据时的实际合同核对，不能假定 GitHub 代码
授权覆盖该数据。这里不购买服务、不使用账户或测试密钥下载价格。

## 供应商公开说明与第三方实现分别是什么

[Sharadar 股票表说明](https://sharadar.com/docs/stocks)称包含活跃和退市证券，
历史自 1997 年 12 月，原字段的 OHLC 为拆股调整价，另有未调整收盘价；
完整未调整 OHLC 需要推算。其[证券元数据](https://sharadar.com/docs/tickers)
描述 `permaticker` 为该供应商的稳定证券/股份类别标识，
[公司行动表](https://sharadar.com/docs/actions)列有代码变化、分红、退市、
收购等行动。以上均为供应商描述，不是本次的数据覆盖、可知时间、实际成交、
终止对价或 PIT 质量验证；公司行动公开字段列表也未明确给出本合同要求的
历史获知时间和实际支付可用时刻。

项目作者称生成面板覆盖 1998–2026 年、约 4,180 万行，并在
[交接说明](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/AGENT_HANDOFF.md#L176-L200)
列出字段。没有下载此数据，故这些行数、覆盖和验证结果只能作为作者声明。

1. [面板源码按当次元数据筛全历史](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_panel.py#L62-L72)，
   [元数据提取对同一 `permaticker` 留最后更新行](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_tickers.py#L55-L59)。
   其中至少交易所字段被[项目自己明确描述为当前属性](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_config.py#L54-L61)，
   不能由此证明历史信号当时可知的交易所或证券资格。
2. [面板把全序列最大涨跌及大幅波动次数聚合后删除该代码全部日期](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_panel.py#L101-L119)。
   将来的异常可导致更早的观测消失，故不满足此前冻结的逐时资格与前缀因果要求；
   作者亦[提醒过滤可能移除真实崩盘](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/AGENT_HANDOFF.md#L303-L309)。
   这不证明每个剔除对象都是有效证券，也不意味着上游未处理表同样执行此筛选。
3. [提取器删除 `lastupdated`、无效开盘等价格行并对同代码日期保留首行](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_prices.py#L51-L68)。
   这不足以保留本合同所需的缺口、版本及冲突证据。用于复原未调整 OHLC 的
   [分段中位数](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_prices.py#L113-L130)
   可使用同段后续行；`raw_view` 又对重建后的
   [开盘价进行裁剪](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_prices.py#L141-L161)。
   重建价格是否等于原始成交开盘，仍需独立验证。
4. [S&P 成分重建](https://github.com/tenicho/data-cleaning/blob/a34d6cfa3f5313bdb77c76a57d305382bc1c54dd/scripts/sharadar/sh_sp500.py#L68-L101)
   按单一日期处理快照和增删；该过程未证明这些观察及其修订在历史信号时点已知。
   成分列表也不能替代原合同规定的全美普通股市场宇宙。

## 合成反例：未来价格更改会改变过去面板

下面直接调用固定提交的 `sh_panel.build`，只构造两只虚拟股票和两个日期。
第二次仅把 A 的后一天价格从 10 改为 100，验证前一天 A 从输出中消失。
为使两只股票的夹具不被稀疏日过滤，明确将 `MIN_NAMES_PER_DAY` 设为 1；
其他质量阈值保留作者默认值。此例证明源码所实现的路径，不证明任何真实
供应商价格错误，也不计算因子收益。

```bash
git clone https://github.com/tenicho/data-cleaning.git /tmp/vibe_tenicho_source_review
git -C /tmp/vibe_tenicho_source_review checkout a34d6cfa3f5313bdb77c76a57d305382bc1c54dd
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import pandas as pd
sys.path.insert(0, '/tmp/vibe_tenicho_source_review/scripts/sharadar')
import sh_config as cfg
import sh_panel
with TemporaryDirectory(prefix='vibe-sh-pit-') as d:
    cfg.DATA_DIR = Path(d)
    cfg.MIN_NAMES_PER_DAY = 1
    tk = pd.DataFrame({'ticker':['A','B'], 'permaticker':[1,2],
        'category':['Domestic Common Stock']*2, 'exchange':['NYSE']*2,
        'isdelisted':['N']*2, 'sector':['test']*2})
    tk.to_parquet(cfg.path(cfg.TICKERS_FILE), index=False)
    prices = pd.DataFrame([{'date':pd.Timestamp(day), 'ticker':name,
        'open':10., 'high':10., 'low':10., 'close':10., 'closeadj':10.,
        'closeunadj':10., 'volume':100.} for name in ('A','B')
        for day in ('2020-01-02','2020-01-03')])
    prices.to_parquet(cfg.path(cfg.PRICES_FILE), index=False)
    normal = sh_panel.build(verbose=False)
    future = prices.copy()
    future.loc[(future.ticker == 'A') & (future.date == pd.Timestamp('2020-01-03')),
        ['open','high','low','close','closeadj','closeunadj']] = 100.
    future.to_parquet(cfg.path(cfg.PRICES_FILE), index=False)
    changed = sh_panel.build(verbose=False)
    before = normal.loc[normal.date == pd.Timestamp('2020-01-02'), 'ticker'].astype(str).tolist()
    after = changed.loc[changed.date == pd.Timestamp('2020-01-02'), 'ticker'].astype(str).tolist()
    print(before, after)
    assert before == ['A','B'] and after == ['B']
PY
```

本机以 Python 3.11、pandas 和 PyArrow 实际运行结果为 `['A', 'B'] ['B']`。
未来若单独取得上游授权数据，应重新检查原始数据的版本、证券主表历史、
行动时间及成交证据，并使用保留缺口的因果适配器；本报告不能替代该验证。

## 其他公开线索

- [SEC Form 25 的官方表格](https://www.sec.gov/about/forms/form25.pdf)及原始
  EDGAR 备案可为特定退市通知提供证据；它们并不是完整日线、全市场证券主表
  或已验证的最后成交价。另一来源
  [BlackFalcon Form 25/15 目录项目](https://github.com/BlackFalconData-org/delisted-stocks-list)
  指向 Apify 服务，具体访问费用和使用权尚未核实；其说明注明部分日期为推算，
  Form 15 与交易所摘牌也应区分。
- [Stock-Data](https://github.com/TylerJForstrom/Stock-Data) 归档 SEC 和交易所
  名录，但其说明仅从采集启动后重建历史，XBRL 重建的分红不含除息日，因而不能
  单独覆盖本合同 2004–2025 年逐日行情与公司行动。
- [QuantConnect US Equity Security Master 说明](https://raw.githubusercontent.com/QuantConnect/Documentation/master/single-page/Quantconnect-Writing-Algorithms-Python.pdf)
  描述自 1998 年的行动与代码映射；实际获取、适用授权、历史版本和与本账户
  模型一致性尚未核验，不能直接视为免费可下载或已准入数据。
