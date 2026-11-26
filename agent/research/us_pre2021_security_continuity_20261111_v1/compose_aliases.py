"""Restore dated same-share aliases using the owning native lineage adapter."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"]="false"

import argparse
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.local_loader import DataLoader
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from capture_sources import HERE,read,save,sha


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage",required=True,choices=("sina_alias_lineage_v1","sina_alias_lineage_v2"))
    stage=parser.parse_args().stage
    protocol=read(HERE/"protocol.json")
    reviews={r["anchor"]:r for r in read(HERE/"identity_review.json")["relations"]}
    market=__import__("exchange_calendars").get_calendar("XNYS")
    expected=market.sessions_in_range("2019-01-01","2022-12-31")
    records=read(HERE/"runtime/sina_missing_v1/receipts.json")+read(HERE/"runtime/sina_alias_tails_v1/receipts.json")
    quotes={r["symbol"]:r for r in records if r["status"]=="captured"}
    out=HERE/"runtime"/stage
    out.mkdir(exist_ok=False)
    output,bridges=[],[]
    classes={"FB":"Class A common stock","WLTW":"Ordinary shares"}
    for pair in protocol["aliases"]:
        anchor,provider=pair["anchor"],pair["provider"]
        info=reviews[anchor]
        pieces=[]
        for symbol,begin,end in ((anchor,"2019-01-01",pair["effective"]),(provider,pair["effective"],"2023-01-01")):
            source=quotes[symbol]
            assert sha(source["path"])==source["sha256"]
            pieces.append(dict(provider_symbol=symbol+".US",valid_from=begin,valid_to=end,
                issuer_cik=info["issuer_cik"],share_class=classes.get(anchor,"Common stock"),quote_currency="USD",
                quantity_ratio=1,notice_known_at=info["evidence_known_at_model"],effective_open=info["effective_open"],
                notice_source=pair["url"],source_path=source["path"],source_sha256=source["sha256"]))
        frame,evidence=compose_ticker_lineage(anchor+".US",pieces,expected)
        file=out/(anchor+".csv")
        frame.to_csv(file,index_label="date")
        evidence.update(path=str(file),sha256=sha(file),rows=len(frame),source_same_share_notice_review=info,
                        current_ticker_before_effective_date_ignored=True)
        output.append(evidence)
        bridges.append(dict(symbol=anchor+".US",type="csv",path=str(file),columns={}))
    config=out/"bridge.yaml"
    config.write_text(yaml.safe_dump(dict(sources=bridges),sort_keys=False))
    actual=DataLoader(config_path=config).fetch([r["symbol"]for r in bridges],"2019-01-01","2022-12-31",interval="1D")
    assert len(actual)==5
    for row in output:
        frame=actual[row["canonical_symbol"]]
        expected=pd.read_csv(row["path"],index_col=0,parse_dates=True,float_precision="round_trip")
        assert frame.index.equals(expected.index)
        np.testing.assert_allclose(frame[["open","high","low","close","volume"]],expected[["open","high","low","close","volume"]],rtol=1e-14,atol=1e-12)
    review_name="composed_alias_review.json" if stage.endswith("_v1") else "composed_alias_review_v2.json"
    save(HERE/review_name,dict(native_adapter="backtest.loaders.ticker_lineage_inputs.compose_ticker_lineage",
        native_adapter_sha256=sha(HERE.parents[2]/"agent/backtest/loaders/ticker_lineage_inputs.py"),
        relations=output,native_local_loader_frames=5,complete_quote_rows=sum(r["rows"]for r in output),
        wrong_period_ticker_data_not_used=True,full_strategy_admission=False,new_accounts_run=0))
    print("COMPOSED_ALIASES",len(output),"native frames",len(actual),"rows",sum(r["rows"]for r in output),flush=True)


if __name__=="__main__":main()
