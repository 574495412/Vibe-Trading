"""News identity/clock preservation, not sentiment or return validation."""
import json
from datetime import datetime
from src.tools.stock_news_tool import _yahoo_article,_bare_query,StockNewsTool,yahoo_client


def test_yahoo_preserves_clock_entity_tags_and_provider_identity():
    result=_yahoo_article(dict(title='News',providerPublishTime=1704067200,uuid='source-v1',relatedTickers=['aapl','AAPL','NVDA',None,'' ]))
    assert result['published_at']=='2024-01-01T00:00:00+00:00'
    assert result['provider_article_id']=='source-v1'
    assert result['related_tickers']==['AAPL','NVDA']


def test_missing_news_clock_and_entity_tags_are_explicit_unknowns():
    result=_yahoo_article(dict(title='General story',providerPublishTime='not-a-clock',relatedTickers=None))
    assert result['published_at'] is None and result['related_tickers']==[]
    assert result['provider_article_id'] is None


def test_share_class_is_not_removed_with_exchange_suffix():
    assert _bare_query('BRK.B.US')=='BRK.B'
    assert _bare_query('0700.HK')=='0700'


def test_current_news_envelope_never_claims_historical_or_complete_coverage():
    result=json.loads(StockNewsTool._ok('us','yahoo',dict(articles=[])))
    assert datetime.fromisoformat(result['data']['retrieved_at']).tzinfo is not None
    assert result['data']['historical_archive'] is False and result['data']['coverage_complete'] is False


def test_stock_news_uses_existing_provider_listing_mapping(monkeypatch):
    captured=[]
    monkeypatch.setattr(yahoo_client,'search_news',lambda query,limit:captured.append(query) or [])
    assert json.loads(StockNewsTool().execute(code='BRK.B.US'))['ok']
    assert json.loads(StockNewsTool().execute(code='00700.HK'))['ok']
    assert captured==['BRK-B','0700.HK']
