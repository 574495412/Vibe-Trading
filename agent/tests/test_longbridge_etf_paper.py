from datetime import datetime, timezone
from decimal import Decimal as D
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.trading.longbridge_paper_runtime import paper_config, private_values, safe_error, readiness, notify
from src.trading.longbridge_paper_execution import PaperExecution
from src.trading.longbridge_etf_paper import account_from_orders, monthly_slot, SOURCE


def test_paper_guard_is_always_explicit_and_old_sdk_fails_closed():
    calls = []
    api = SimpleNamespace(Config=SimpleNamespace(from_apikey=lambda **kw: calls.append(kw)))
    values = dict(LONGBRIDGE_APP_KEY='key', LONGBRIDGE_APP_SECRET='secret', LONGBRIDGE_ACCESS_TOKEN='token')
    paper_config(api, values)
    assert calls[0]['enable_papertrading'] is True
    assert calls[0]['http_url'] == 'https://openapi.longbridge.com'
    with pytest.raises(AttributeError):
        paper_config(SimpleNamespace(Config=object()), values)


def test_copy_reader_limits_fields_and_disables_expansion(tmp_path, monkeypatch):
    monkeypatch.setenv('UNRELATED_SECRET', 'must-not-expand')
    p = tmp_path/'env'
    p.write_text('LONGBRIDGE_APP_KEY=${UNRELATED_SECRET}\nCRYPTO_SECRET=hidden\n')
    p.chmod(0o600)
    assert private_values(p, ('LONGBRIDGE_APP_KEY',)) == {'LONGBRIDGE_APP_KEY': '${UNRELATED_SECRET}'}
    p.chmod(0o644)
    with pytest.raises(PermissionError):
        private_values(p, ('LONGBRIDGE_APP_KEY',))


def test_error_receipt_does_not_log_credential_text():
    receipt = safe_error(RuntimeError('secret-value code=401003'))
    assert receipt['error_codes'] == ['401003']
    assert 'secret-value' not in json.dumps(receipt)


def test_converted_account_nav_never_counts_as_usd_cash():
    estimates = {s: {'cash_max_qty':'0','margin_max_qty':'4000'} for s in ('QUAL.US','MTUM.US')}
    state, cash = readiness([{'currency':'HKD','available_cash':'700000'}], [], [], estimates)
    assert state == 'WAIT_USD_CASH' and cash == '0'


def test_ambiguous_submit_is_reconciled_never_retried(tmp_path):
    path = tmp_path/'one.json'
    path.write_text('{}')
    engine = PaperExecution.__new__(PaperExecution)
    engine.root = tmp_path
    engine.reconcile = lambda name: {'recovered': name}
    assert engine.submit('one', 'QUAL.US', 'Buy', 1, 100) == {'recovered': 'one'}


def test_reject_other_symbols_fractional_sizes_and_extra_capital(tmp_path):
    engine = PaperExecution.__new__(PaperExecution)
    engine.root = tmp_path
    for symbol, qty, budget in [('3690.HK', 1, 100), ('QUAL.US', '.5', 100), ('QUAL.US', 1, 10001)]:
        with pytest.raises(ValueError):
            engine.submit('x', symbol, 'Buy', qty, budget)


def sample_order(side, qty, price, status='Filled', fee='0', session='2026-12-01'):
    return {'symbol':'QUAL.US', 'side':side, 'quantity':qty, 'price':price, 'execution_session':session,
            'detail':{'executed_quantity':qty,'executed_price':price,'charge_total':fee,'charge_currency':'USD',
                      'status':'OrderStatus.'+status}}


def test_sale_proceeds_cannot_fund_same_day_rebuy_and_restart_is_pure():
    calendar = json.loads((SOURCE/'paper_calendar.json').read_text())
    orders = {'a': sample_order('Buy','10','50',fee='2'), 'b':sample_order('Sell','2','60',fee='1')}
    now = datetime(2026,12,1,16,tzinfo=timezone.utc)
    a = account_from_orders(orders,calendar,now)
    assert a == account_from_orders(json.loads(json.dumps(orders)),calendar,now)
    cash,reserved,unsettled,pos = a
    assert cash == D('9498') and unsettled == D('119') and pos['QUAL.US'] == 8
    after = account_from_orders(orders,calendar,datetime(2026,12,2,22,tzinfo=timezone.utc))
    assert after[0] == D('9617') and after[2] == 0


def test_capital_breach_and_non_usd_fees_fail_closed():
    calendar = json.loads((SOURCE/'paper_calendar.json').read_text())
    now = datetime(2026,12,1,16,tzinfo=timezone.utc)
    with pytest.raises(ValueError,match='ISOLATED'):
        account_from_orders({'x':sample_order('Buy','1000','60')},calendar,now)
    o=sample_order('Buy','1','60',fee='1');o['detail']['charge_currency']='HKD'
    with pytest.raises(ValueError,match='FX_RECONCILIATION'):
        account_from_orders({'x':o},calendar,now)


def test_month_end_decisions_cannot_start_early():
    calendar = json.loads((SOURCE/'paper_calendar.json').read_text())
    assert monthly_slot(calendar,datetime(2026,11,5,16,tzinfo=timezone.utc)) is None
    assert monthly_slot(calendar,datetime(2026,11,30,21,4,tzinfo=timezone.utc)) is None
    assert monthly_slot(calendar,datetime(2026,11,30,21,5,tzinfo=timezone.utc)) == ('2026-11-30','2026-12-01')


def test_wechat_success_is_deduplicated(tmp_path, monkeypatch):
    env=tmp_path/'notification.env'
    env.write_text('WECHAT_WORK_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test\n');env.chmod(0o600)
    calls=[]
    def post(*a,**kw):
        calls.append(1)
        return SimpleNamespace(status_code=200,json=lambda:{'errcode':0})
    monkeypatch.setattr('requests.post',post)
    state={'state':'WAIT_MONTH_END','strategy_capital_usd':'10000','execution_active':True}
    assert notify(tmp_path,env,state)['delivery_accepted']
    assert notify(tmp_path,env,state)['deduplicated']
    assert len(calls)==1


@pytest.mark.parametrize("early_entry", [False, True])
def test_monthly_dispatch_restart_does_not_duplicate_or_spend_other_account_cash(tmp_path, monkeypatch, early_entry):
    import src.trading.longbridge_etf_paper as strategy
    from src.trading.longbridge_paper_runtime import save
    decision = "2026-11-05" if early_entry else "2026-11-30"
    session = "2026-11-06" if early_entry else "2026-12-01"
    clock = [datetime.fromisoformat(decision + "T21:06:00+00:00")]
    if early_entry:
        save(tmp_path/"execution_release.json", {"initial_entry": {"enabled": True, "decision_session": decision, "execution_session": session, "authorized_at_utc": clock[0].isoformat()}})
    class Clock:
        @staticmethod
        def now(tz): return clock[0]
        fromisoformat = datetime.fromisoformat
    monkeypatch.setattr(strategy,'datetime',Clock)
    proof=tmp_path/'diagnostic';proof.mkdir()
    save(proof/'receipt.json',{'passed':True,'buy_fills':[{}],'sell_fills':[{}]})
    pack={'bars':{s:{decision:{'close':price,'volume':'1000000'}} for s,price in [('QUAL','50'),('MTUM','60')]}}
    monkeypatch.setattr(strategy,'verified_pack',lambda day:(pack,'test-source-hash'))
    submitted=[]
    class Engine:
        def __init__(self,credentials,root):
            self.root=root;root.mkdir(exist_ok=True)
            self.trade=SimpleNamespace(cash_flow=lambda **kw:[])
            self.quote=SimpleNamespace(quote=lambda syms:[SimpleNamespace(timestamp=clock[0],volume=1000000,last_done=D(60 if syms[0]=='MTUM.US' else 50))],
                depth=lambda s:SimpleNamespace(asks=[SimpleNamespace(price=D(60 if s=='MTUM.US' else 50))],bids=[SimpleNamespace(price=D(60 if s=='MTUM.US' else 50))]))
        def submit(self,name,symbol,side,qty,budget,**kw):
            assert budget<=10000 and qty*kw['limit_price']+10<=budget
            submitted.append(name)
            entry=sample_order(side,str(qty),str(kw['limit_price']),fee='2',session=kw['execution_session'])
            entry.update(symbol=symbol,order_id=name)
            save(self.root/(name+'.json'),entry)
            return entry
        def reconcile(self,name):return json.loads((self.root/(name+'.json')).read_text())
    monkeypatch.setattr(strategy,'PaperExecution',Engine)
    snapshot={'existing_positions':[{'symbol':'3690.HK','quantity':'900'}], 'broker_orders':[],
              'indicative_prices':{'MTUM.US':'60','QUAL.US':'50'}}
    before=strategy.strategy_step('unused',tmp_path,snapshot)
    assert before['state']==('INITIAL_TARGET_READY_WAIT_OPEN' if early_entry else 'TARGET_READY_WAIT_NEXT_OPEN') and submitted==[]
    clock[0]=datetime.fromisoformat(session + "T14:30:10+00:00")
    after=strategy.strategy_step('unused',tmp_path,snapshot)
    assert len(submitted)==2 and D(after['strategy_cash_usd'])>=0
    snapshot['existing_positions'] += [{'symbol':s,'quantity':q} for s,q in after['strategy_positions'].items()]
    clock[0]=datetime.fromisoformat(session + "T14:31:10+00:00")
    again=strategy.strategy_step('unused',tmp_path,snapshot)
    assert len(submitted)==2 and again['strategy_positions']==after['strategy_positions']


def test_missing_month_end_target_is_not_backfilled_at_open(tmp_path, monkeypatch):
    import src.trading.longbridge_etf_paper as strategy
    from src.trading.longbridge_paper_runtime import save
    class Clock:
        @staticmethod
        def now(tz):return datetime(2026,12,1,14,31,tzinfo=timezone.utc)
        fromisoformat = datetime.fromisoformat
    monkeypatch.setattr(strategy,'datetime',Clock)
    proof=tmp_path/'diagnostic';proof.mkdir()
    save(proof/'receipt.json',{'passed':True,'buy_fills':[{}],'sell_fills':[{}]})
    snapshot={'existing_positions':[],'broker_orders':[], 'indicative_prices':{'MTUM.US':'60','QUAL.US':'50'}}
    result=strategy.strategy_step('unused',tmp_path,snapshot)
    assert result['state']=='MISSED_DECISION_NO_BACKFILL' and result['strategy_orders']==0


def test_initial_entry_requires_adjacent_future_session_and_actual_authorization():
    from src.trading.longbridge_etf_paper import initial_entry_slot
    calendar = json.loads((SOURCE/'paper_calendar.json').read_text())
    now = datetime(2026, 11, 6, 6, tzinfo=timezone.utc)
    release = {'initial_entry': {'enabled': True, 'decision_session': '2026-11-05', 'execution_session': '2026-11-06', 'authorized_at_utc': now.isoformat()}}
    assert initial_entry_slot(calendar, now, release) == ('2026-11-05', '2026-11-06')
    assert initial_entry_slot(calendar, now, {}) is None
    release['initial_entry']['execution_session'] = '2026-11-09'
    with pytest.raises(ValueError, match='NEXT_SESSION'):
        initial_entry_slot(calendar, now, release)
    release['initial_entry']['execution_session'] = '2026-11-06'
    release['initial_entry']['authorized_at_utc'] = '2026-11-06T14:31:00+00:00'
    with pytest.raises(ValueError, match='PREOPEN'):
        initial_entry_slot(calendar, now, release)


def test_hk_executor_enforces_lots_cap_and_preserves_three_decimal_price(tmp_path):
    engine = PaperExecution.__new__(PaperExecution)
    engine.root = tmp_path
    engine.symbols = ('3988.HK',)
    engine.currency = 'HKD'
    engine.capital_limit = D(100000)
    engine.board_lots = {'3988.HK': 1000}
    for quantity, budget in [(1, 100), (1000, 100001)]:
        with pytest.raises(ValueError):
            engine.submit('invalid', '3988.HK', 'Buy', quantity, budget)
    engine.quote = SimpleNamespace(depth=lambda s: SimpleNamespace(asks=[SimpleNamespace(price=D('4.123'))]))
    engine.api = SimpleNamespace(OrderType=SimpleNamespace(LO='LO'), OrderSide=SimpleNamespace(Buy='Buy'))
    engine.trade = SimpleNamespace(estimate_max_purchase_quantity=lambda **kw: SimpleNamespace(cash_max_qty=0, margin_max_qty=100000))
    with pytest.raises(ValueError, match='buying_power'):
        engine.submit('no_margin', '3988.HK', 'Buy', 1000, 5000, limit_price=D('4.123'))
    assert not list(tmp_path.glob('*.json'))
