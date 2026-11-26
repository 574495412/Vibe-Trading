from backtest.loaders import _http


def test_stream_opt_in_preserves_default_http_contract(monkeypatch):
    calls=[]
    class Session:
        def get(self,url,**kwargs):calls.append((url,kwargs));return object()
    monkeypatch.setattr(_http,'_session_for',lambda key:Session())
    monkeypatch.setattr(_http._THROTTLE,'wait',lambda *args:None)
    _http.throttled_get('https://example.com/a',host_key='test',min_interval=1)
    _http.throttled_get('https://example.com/b',host_key='test',min_interval=1,stream=True)
    assert 'stream' not in calls[0][1] and calls[1][1]['stream'] is True
    assert calls[0][1]['timeout']==calls[1][1]['timeout']==15
