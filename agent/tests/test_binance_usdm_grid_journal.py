import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import os
from select import select
import sqlite3
import subprocess
import sys
from threading import Barrier, Event
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

import pytest

from src.trading.connectors.binance import sdk
from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_grid_journal import GridMarginAdmission, UsdMGridJournal
from src.trading.connectors.binance.usdm_margin_reservations import (
    UsdMEntryBudgetExceeded,
    UsdMMarginReconciliation,
    UsdMSharedMarginReservations,
    margin_account_scope,
)


D = Decimal
SYMBOL = "HYPEUSDT"


class MissingOrder(Exception):
    pass


class Venue:
    urls = {"api": {key: "https://fapi.binance.com/fapi/" + version for key, version in (
        ("fapiPrivate", "v1"), ("fapiPrivateV2", "v2"), ("fapiPrivateV3", "v3"),
    )}}

    def __init__(self):
        self.responses = {}
        self.trades = {}
        self.position = "0"
        self.entry_price = "60.000"
        self.wallet_position = "0"
        self.wallet_clock = 1700000000000
        self.available = "100"
        self.leverage = 16
        self.margin_type = "CROSSED"
        self.auto_add_margin = False
        self.demo_cancel_execution = "0.52"
        self.new_order_error = None
        self.new_order_receipt = None

    def fapiprivate_get_order(self, query):
        try:
            return self.responses[query["origClientOrderId"]]
        except KeyError:
            raise MissingOrder() from None

    def fapiprivate_get_usertrades(self, query):
        return self.trades.get(query["orderId"], [])

    def fapiprivate_get_positionside_dual(self):
        return {"dualSidePosition": False}

    def fapiprivatev3_get_positionrisk(self, query):
        return [{"symbol": SYMBOL, "positionSide": "BOTH", "marginAsset": "USDT", "positionAmt": self.position,
                 "entryPrice": self.entry_price if D(self.position) else "0", "updateTime": 1700000000000}]

    def fapiprivate_get_openorders(self, query):
        return [row for row in self.responses.values() if row["status"] in {"NEW", "PARTIALLY_FILLED"}]

    def fapiprivate_get_openalgoorders(self, query):
        return []


def intent(client, side, quantity="10"):
    return {"symbol": SYMBOL, "newClientOrderId": client, "positionSide": "BOTH", "type": "LIMIT",
            "side": side, "price": "60.000", "quantity": quantity, "reduceOnly": "true" if side == "SELL" else "false"}


def report(venue, fields, order_id, status, executed, fills=()):
    venue.responses[fields["newClientOrderId"]] = {**fields, "orderId": order_id, "clientOrderId": fields["newClientOrderId"],
        "origQty": fields["quantity"], "executedQty": executed, "status": status, "reduceOnly": fields["side"] == "SELL",
        "updateTime": 1700000000000}
    venue.trades[order_id] = [{"symbol": SYMBOL, "positionSide": "BOTH", "orderId": order_id, "side": fields["side"],
                               "buyer": fields["side"] == "BUY", "id": event_id, "time": 1700000000000, "maker": True,
                               "qty": amount, "price": fields["price"], "commission": "0.01", "commissionAsset": "USDT",
                               "realizedPnl": "0.0"} for event_id, amount in fills]


@pytest.fixture()
def grid(tmp_path, monkeypatch):
    venue = Venue()
    config = sdk.BinanceConfig(profile="live-readonly", market_type="usdm", api_key="fixture", api_secret="fixture")
    monkeypatch.setattr(sdk, "_exchange", lambda _: venue)
    monkeypatch.setattr(sdk, "_require_ccxt", lambda: SimpleNamespace(OrderNotFound=MissingOrder))
    return tmp_path / "grid.sqlite3", config, venue


def open_long(journal, venue):
    buy = intent("open", "BUY")
    journal.record_intent(buy, known_order_id=101)
    report(venue, buy, 101, "FILLED", "10", [(1, "6"), (2, "4"), (2, "4")])
    venue.position = "10"
    opened = journal.reconcile("open")
    assert opened.released and opened.executed == 10
    assert [event.trade_id for event in opened.fills] == [1, 2]
    return opened


def test_unknown_submission_is_recovered_and_deduplicated_after_restart(grid):
    path, config, venue = grid
    journal = UsdMGridJournal(path, config, SYMBOL)
    buy = intent("open", "BUY")
    journal.record_intent(buy)
    assert not journal.reconcile("open").released
    with pytest.raises(UsdMObservationError, match="unresolved order"):
        journal.startup()
    report(venue, buy, 101, "FILLED", "10", [(1, "6"), (2, "4"), (2, "4")])
    venue.position = "10"
    recorded = journal.reconcile("open")
    assert recorded.broker_order_id == 101 and recorded.released
    after_restart = UsdMGridJournal(path, config, SYMBOL)
    assert after_restart.reconcile("open") == recorded
    assert after_restart.startup().quantity == 10


def test_strategy_state_stays_with_the_owned_intent_across_restart(grid):
    path, config, venue = grid
    buy = intent("root", "BUY")
    state = {"phase": "aggressive_root", "fallback_ms": "1700000001000"}
    UsdMGridJournal(path, config, SYMBOL).record_intent(buy, known_order_id=101, strategy_state=state)
    report(venue, buy, 101, "PARTIALLY_FILLED", "3", [(1, "3")])
    venue.position = "3"
    restarted = UsdMGridJournal(path, config, SYMBOL)
    restarted.reconcile("root")
    _, (order,) = restarted.startup_with_history()
    assert order.intent == buy
    assert order.strategy_state == state
    assert order.executed == D(3)
    with pytest.raises(UsdMObservationError):
        restarted.record_intent(buy, strategy_state={**state, "fallback_ms": "1700000001001"})


def test_rollback_of_fills_and_inventory_keeps_old_reservation_on_restart(grid):
    path, config, venue = grid
    journal = UsdMGridJournal(path, config, SYMBOL)
    open_long(journal, venue)
    exit_order = intent("exit", "SELL")
    journal.record_intent(exit_order, known_order_id=102)
    missing = journal.reconcile("exit")
    assert not missing.released and missing.reserved_reduction == 10
    report(venue, exit_order, 102, "CANCELED", "3", [(3, "3")])
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TRIGGER fail_write BEFORE UPDATE OF quantity ON grid_state
                      BEGIN SELECT RAISE(ABORT, 'simulated disk commit failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="simulated disk commit failure"):
        journal.reconcile("exit")
    restarted = UsdMGridJournal(path, config, SYMBOL)
    assert restarted.order("exit") == missing
    replacement = intent("replacement", "SELL", "7")
    with pytest.raises(UsdMObservationError, match="reserved"):
        restarted.record_intent(replacement)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TRIGGER fail_write")
    recovered = restarted.reconcile("exit")
    assert recovered.released and recovered.executed == 3
    assert recovered.reserved_reduction == 0
    venue.position = "7"
    assert restarted.startup().quantity == 7
    with pytest.raises(UsdMObservationError, match="durable filled long"):
        restarted.record_intent(intent("too-large", "SELL", "7.01"))
    assert restarted.record_intent(replacement).reserved_reduction == 7


def test_partially_filled_working_reduction_cannot_be_replaced(grid):
    path, config, venue = grid
    journal = UsdMGridJournal(path, config, SYMBOL)
    open_long(journal, venue)
    exit_order = intent("exit", "SELL")
    journal.record_intent(exit_order, known_order_id=102)
    report(venue, exit_order, 102, "PARTIALLY_FILLED", "3", [(3, "3")])
    venue.position = "7"
    observed = journal.reconcile("exit")
    assert not observed.released and observed.reserved_reduction == 7
    verified, history = journal.startup_with_history()
    assert verified.open_client_order_ids == ("exit",)
    assert [(order.intent["newClientOrderId"], order.executed, order.released) for order in history] == [
        ("open", D(10), True), ("exit", D(3), False),
    ]
    with pytest.raises(UsdMObservationError, match="reserved"):
        journal.record_intent(intent("duplicate-reduction", "SELL", "1"))
    venue.position = "6"
    with pytest.raises(UsdMObservationError, match="inventory does not match"):
        journal.startup()


def test_competing_fill_reconciliations_commit_the_same_trade_once(grid, monkeypatch):
    path, config, venue = grid
    journals = [UsdMGridJournal(path, config, SYMBOL) for _ in range(2)]
    order = intent("open", "BUY")
    journals[0].record_intent(order, known_order_id=101)
    report(venue, order, 101, "FILLED", "10", [(1, "10")])
    venue.position = "10"
    reader = sdk.read_usdm_limit_order_fill_evidence
    simultaneous = Barrier(2, timeout=5)

    def synchronized(*args, **kwargs):
        result = reader(*args, **kwargs)
        simultaneous.wait()
        return result

    def reconcile(journal):
        try:
            return journal.reconcile("open").status
        except UsdMObservationError as error:
            return str(error)

    monkeypatch.setattr(sdk, "read_usdm_limit_order_fill_evidence", synchronized)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(reconcile, journals))
    assert sorted(outcomes) == ["FILLED", "Grid order changed during reconciliation, retry the read"]
    assert journals[1].startup().quantity == 10


def test_startup_rejects_journal_changes_during_venue_reads(grid, monkeypatch):
    path, config, venue = grid
    journal = UsdMGridJournal(path, config, SYMBOL)
    open_long(journal, venue)
    reader = sdk.read_usdm_grid_startup

    def changed(*args, **kwargs):
        checked = reader(*args, **kwargs)
        journal.record_intent(intent("new", "BUY"))
        return checked

    monkeypatch.setattr(sdk, "read_usdm_grid_startup", changed)
    with pytest.raises(UsdMObservationError, match="changed during startup"):
        journal.startup()


def test_journal_cannot_be_opened_under_a_different_symbol_or_identity(grid):
    path, config, _ = grid
    UsdMGridJournal(path, config, SYMBOL)
    with pytest.raises(UsdMObservationError, match="different symbol or API identity"):
        UsdMGridJournal(path, config, "BTCUSDT")
    other = sdk.BinanceConfig(profile="live-readonly", market_type="usdm", api_key="different", api_secret="fixture")
    with pytest.raises(UsdMObservationError, match="different symbol or API identity"):
        UsdMGridJournal(path, other, SYMBOL)


def _signed_venue(monkeypatch, *, demo):
    ccxt = pytest.importorskip("ccxt")
    venue = Venue()
    requests = []

    def fetch(client, url, method="GET", headers=None, body=None):
        parsed = urlsplit(url)
        assert (parsed.scheme, parsed.netloc) == ("https", "demo-fapi.binance.com" if demo else "fapi.binance.com")
        assert bool(client.options.get("enableDemoTrading")) is demo
        assert client.session.max_redirects == 0
        fields = dict(parse_qsl(parsed.query or body))
        if parsed.path == "/fapi/v1/premiumIndex":
            assert method == "GET" and fields == {"symbol": SYMBOL}
            return {"symbol": SYMBOL, "markPrice": "60.000"}
        assert headers["X-MBX-APIKEY"] == ("demo-fixture" if demo else "mainnet-fixture")
        assert len(fields.pop("signature")) == 64
        assert int(fields.pop("timestamp")) > 0
        fields.pop("recvWindow", None)
        requests.append((method, parsed.path, fields))
        path = parsed.path
        if path == "/fapi/v1/order":
            if method == "POST":
                if venue.new_order_error is not None:
                    error = {"code": venue.new_order_error, "msg": "fixture order response"}
                    client.handle_errors(400, "Bad Request", url, method, {}, json.dumps(error), error, headers, body)
                    raise AssertionError("The Binance error response should raise a CCXT exception")
                if venue.new_order_receipt is not None:
                    return venue.new_order_receipt(fields)
                report(venue, fields, 569 + len(venue.responses), "NEW", "0")
                raise ccxt.RequestTimeout("accepted before the response was lost")
            if method == "DELETE":
                assert fields["symbol"] == SYMBOL
                row = next(row for row in venue.responses.values() if row["orderId"] == int(fields["orderId"]))
                row.update(status="CANCELED", executedQty=(venue.demo_cancel_execution if demo and venue.demo_cancel_execution is not None else row["executedQty"]))
                return dict(row)
            try:
                return dict(venue.fapiprivate_get_order(fields))
            except MissingOrder:
                raise ccxt.OrderNotFound("not found") from None
        if path == "/fapi/v1/userTrades":
            return venue.fapiprivate_get_usertrades({"orderId": int(fields["orderId"])})
        if path == "/fapi/v1/positionSide/dual":
            return venue.fapiprivate_get_positionside_dual()
        if path == "/fapi/v3/positionRisk":
            return venue.fapiprivatev3_get_positionrisk(fields)
        if path == "/fapi/v1/openOrders":
            return venue.fapiprivate_get_openorders(fields)
        if path == "/fapi/v1/openAlgoOrders":
            return venue.fapiprivate_get_openalgoorders(fields)
        if path == "/fapi/v1/accountConfig":
            return {"dualSidePosition": False, "multiAssetsMargin": False, "canTrade": True, "updateTime": 1700000000000}
        if path == "/fapi/v1/symbolConfig":
            return [{"symbol": SYMBOL, "leverage": venue.leverage, "marginType": venue.margin_type,
                     "isAutoAddMargin": venue.auto_add_margin, "maxNotionalValue": "10000"}]
        if path == "/fapi/v3/balance":
            alias = "demo-shared-venue-alias" if demo else "mainnet-shared-venue-alias"
            return [{"asset": "USDT", "accountAlias": alias, "availableBalance": venue.available}]
        if path == "/fapi/v3/account":
            return {"assets": [{"asset": "USDT", "updateTime": venue.wallet_clock, "availableBalance": venue.available}],
                    "positions": [{"symbol": SYMBOL, "positionSide": "BOTH", "positionAmt": venue.wallet_position,
                                   "initialMargin": "2.08" if D(venue.wallet_position) else "0",
                                   "updateTime": venue.wallet_clock}] if D(venue.wallet_position) else []}
        raise AssertionError(f"Unexpected demo REST path {path}")

    monkeypatch.setattr(ccxt.binanceusdm, "fetch", fetch)
    # Timing tests install their own deterministic throttle after binding this fake venue.
    monkeypatch.setattr(ccxt.binanceusdm, "throttle", lambda *_: None)
    monkeypatch.setattr(sdk, "getproxies", lambda: {})
    config = sdk.BinanceConfig.from_mapping(
        {"market_type": "usdm", "profile": "paper" if demo else "live-readonly", "readonly": not demo,
         "api_key": "demo-fixture" if demo else "mainnet-fixture", "api_secret": "fixture-secret",
         "testnet_host": "https://fapi.binance.com"}
    )
    return ccxt, venue, config, requests


@pytest.fixture()
def demo(monkeypatch):
    return _signed_venue(monkeypatch, demo=True)


@pytest.mark.parametrize("state", [
    "sent", "expired", "route_revoked", "nfi_reserve_increased", "nfi_reserve_unavailable",
    "nfi_reserve_increased_with_room",
])
def test_mainnet_checks_deadline_and_route_after_the_http_client_throttle(tmp_path, monkeypatch, state):
    from src.trading.connectors.binance import usdm_grid_journal

    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    venue.available = "100"
    now = 1796507100600
    expiry = now + 500
    cost_before_post = ccxt.binanceusdm().describe()["api"]["fapiPrivate"]["post"]["order"]["cost"]
    route = ExitStack()
    reserve = D("10")

    def advancing_throttle(_client, cost=None):
        nonlocal now, reserve
        if cost == cost_before_post:
            now = expiry if state == "expired" else expiry - 1
            if state == "route_revoked":
                route.close()
            if state == "nfi_reserve_increased":
                reserve = D("99")
            if state == "nfi_reserve_increased_with_room":
                reserve = D("95")
            if state == "nfi_reserve_unavailable":
                reserve = None

    monkeypatch.setattr(ccxt.binanceusdm, "throttle", advancing_throttle)
    monkeypatch.setattr(usdm_grid_journal, "time_ns", lambda: now * 1_000_000)
    scope = margin_account_scope("mainnet", "mainnet-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", scope, "mainnet")
    journal = UsdMGridJournal(tmp_path / "grid.sqlite3", config, SYMBOL, enable_leo_mainnet=True,
                             margin_admission=GridMarginAdmission(
                                 ledger, lambda _: D("1"), read_incumbent_reserve=lambda: reserve,
                             ))
    client_id = "leo-" + "8" * 28
    journal.record_intent({**intent(client_id, "BUY", "0.55"), "timeInForce": "GTC"},
                          strategy_state={"runtime_expiry_ms": str(expiry)})
    expects_post = state in {"sent", "nfi_reserve_increased_with_room"}
    with route:
        route.enter_context(ledger.hold_incumbent_hype_route())
        if not expects_post:
            expired = journal.submit_limit(client_id)
            assert expired.status == "UNSENT_EXPIRED" and expired.released
            assert expired.strategy_state[f"runtime_{state}_unsent"] == "true"
            assert ledger.pending_client_id("leo", SYMBOL) is None
        else:
            with pytest.raises(ccxt.RequestTimeout):
                journal.submit_limit(client_id)
            assert journal.order(client_id).status == "SUBMITTING"
            assert ledger.pending_client_id("leo", SYMBOL) == client_id
    posts = [row for method, _, row in requests if method == "POST"]
    assert len(posts) == int(expects_post)
    assert all("maxRetriesOnFailure" not in row for row in posts)


@pytest.mark.parametrize("change", [None, "working_order", "leverage", "wallet", "local_revision", "restart"])
def test_leo_prepares_first_snapshot_before_the_gate_and_rechecks_before_sending(tmp_path, monkeypatch, caplog, change):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow
    from src.trading.connectors.binance import usdm_grid_journal
    caplog.set_level("INFO", logger=usdm_grid_journal.__name__)

    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    monkeypatch.setattr(ccxt.binanceusdm, "throttle", lambda *_: None)
    transports = []
    factory = sdk._usdm_order_exchange
    mark_reads = []
    real_fetch = ccxt.binanceusdm.fetch

    def track_transport(config):
        transport = factory(config)
        transports.append(transport)
        return transport

    monkeypatch.setattr(sdk, "_usdm_order_exchange", track_transport)

    def track_mark(client, url, *args, **kwargs):
        if urlsplit(url).path == "/fapi/v1/premiumIndex":
            mark_reads.append(url)
        return real_fetch(client, url, *args, **kwargs)

    monkeypatch.setattr(ccxt.binanceusdm, "fetch", track_mark)
    boundary = 1796507100000
    decision = boundary + 600
    now = decision - 800
    monkeypatch.setattr(usdm_grid_journal, "time_ns", lambda: now * 1_000_000)
    scope = margin_account_scope("mainnet", "mainnet-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", scope, "mainnet")
    admission = GridMarginAdmission(ledger, lambda _: pytest.fail("Unnecessary second mark read"),
                                    reserve_for_incumbent_usdt=D("2"), taker_fee_rate=D("0.001"))
    path = tmp_path / "grid.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL, enable_leo_mainnet=True, margin_admission=admission)
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    venue.available = "100"
    with ledger.hold_incumbent_hype_route():
        runtime = LeoVenueRuntime(journal, filters, lambda: D("702"), clock=lambda: now)
        assert runtime.prepare_flat_entry(decision)
        assert ledger.pending_client_id("leo", SYMBOL) is None
        assert journal.prepared_flat_history(decision) is None
        before_gate = [endpoint for method, endpoint, _ in requests]
        assert before_gate.count("/fapi/v3/positionRisk") == 1
        assert before_gate.count("/fapi/v3/balance") == 1
        requests.clear()
        transports.clear()
        if change == "working_order":
            report(venue, intent("other", "BUY", "0.55"), 102, "NEW", "0")
        elif change == "leverage":
            venue.leverage = 15
        elif change == "wallet":
            venue.available = "1"
        elif change == "local_revision":
            other = "leo-" + "a" * 28
            journal.record_intent({**intent(other, "BUY", "0.55"), "timeInForce": "GTX"})
            journal.abandon_unsent(other)
        elif change == "restart":
            journal = UsdMGridJournal(path, config, SYMBOL, enable_leo_mainnet=True, margin_admission=admission)
            runtime = LeoVenueRuntime(journal, filters, lambda: D("702"), clock=lambda: now)
        now = decision
        quotes = QuoteWindow()
        quotes.add_minute(ClosedMinute(boundary, boundary + 10, boundary + 20, D("60.142")))
        quotes.add(BookQuote(now - 1, 1, D("60.139"), D("60.140")))
        if change in {"working_order", "leverage", "wallet"}:
            message = {"working_order": "ownership", "leverage": "16x leverage", "wallet": "reserved NFI"}[change]
            with pytest.raises(UsdMObservationError, match=message):
                runtime.tick(now, quotes)
            assert not any(method == "POST" for method, _, _ in requests)
            assert ledger.pending_client_id("leo", SYMBOL) is None
        else:
            with pytest.raises(ccxt.RequestTimeout):
                runtime.tick(now, quotes)
            order, = [fields for method, _, fields in requests if method == "POST"]
            assert order["price"] == "60.141" and order["timeInForce"] == "GTC"
            assert ledger.pending_client_id("leo", SYMBOL) == order["newClientOrderId"]
            price = D(order["price"])
            assert ledger.pending_margin() == D(order["quantity"]) * (price / 16 + price - D(60) + price * D("0.001"))
        position_reads = sum(endpoint == "/fapi/v3/positionRisk" for _, endpoint, _ in requests)
        assert position_reads == (4 if change in {"local_revision", "restart"} else 1)
        if change in {None, "wallet"}:
            assert sum(endpoint == "/fapi/v3/balance" for _, endpoint, _ in requests) == 1
            assert sum(endpoint == "/fapi/v1/accountConfig" for _, endpoint, _ in requests) == 1
            assert transports == []
            assert len(mark_reads) == 1
        transport_logs = [message for message in caplog.messages if message.startswith("Leo root POST")]
        if change in {"working_order", "leverage", "wallet"}:
            assert transport_logs == []
        else:
            assert transport_logs == ["Leo root POST tif=GTC decision_to_transport_ms=0 transport_elapsed_ms=0"]


def test_mainnet_owns_only_hype_limit_orders_after_signed_handoff(tmp_path, monkeypatch, request):
    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    scope = margin_account_scope("mainnet", "mainnet-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", scope, "mainnet")
    route = ExitStack()
    request.addfinalizer(route.close)
    cash = GridMarginAdmission(ledger, lambda _: D("0.10"))
    path = tmp_path / "live-grid.sqlite3"
    with pytest.raises(UsdMObservationError, match="requires HYPEUSDT"):
        UsdMGridJournal(path, config, "BTCUSDT", margin_admission=cash, enable_leo_mainnet=True)
    with pytest.raises(UsdMObservationError, match="requires HYPEUSDT"):
        UsdMGridJournal(path, config, SYMBOL, enable_leo_mainnet=True)
    journal = UsdMGridJournal(path, config, SYMBOL, margin_admission=cash, enable_leo_mainnet=True)
    with pytest.raises(UsdMObservationError, match="different symbol or API identity"):
        UsdMGridJournal(path, config, SYMBOL)
    client_id, unknown_id = "leo-" + "1" * 28, "leo-" + "2" * 28
    root = {**intent(client_id, "BUY", "0.55"), "timeInForce": "GTX"}
    with pytest.raises(UsdMObservationError, match="journal-owned submission"):
        journal.record_intent(root, known_order_id=999)
    journal.record_intent(root)
    assert sdk.place_order(config, symbol=SYMBOL, side="buy")["status"] == "error"
    assert sdk.cancel_order(config, "999", symbol=SYMBOL)["status"] == "error"
    other_scope = margin_account_scope("mainnet", "different-account")
    wrong = UsdMSharedMarginReservations(tmp_path / "wrong-wallet.sqlite3", other_scope, "mainnet")
    wrong_wallet = UsdMGridJournal(tmp_path / "wrong-grid.sqlite3", config, SYMBOL,
                                  margin_admission=replace(cash, reservations=wrong), enable_leo_mainnet=True)
    wrong_wallet.record_intent(root)
    with pytest.raises(UsdMObservationError, match="not the configured shared wallet"):
        wrong_wallet.submit_limit(client_id)
    with pytest.raises(UsdMObservationError, match="exclusive"):
        journal.submit_limit(client_id)
    route.enter_context(ledger.hold_incumbent_hype_route())
    venue.leverage = 15
    with pytest.raises(UsdMObservationError, match="16x leverage"):
        journal.submit_limit(client_id)
    venue.leverage = 16
    stranger = {**intent("someone-else", "BUY", "0.55"), "timeInForce": "GTX"}
    report(venue, stranger, 102, "NEW", "0")
    with pytest.raises(UsdMObservationError, match="ownership"):
        journal.submit_limit(client_id)
    with pytest.raises(UsdMObservationError, match="no matching order"):
        journal.cancel_limit(unknown_id)
    del venue.responses["someone-else"]
    venue.available = "2"
    with pytest.raises(UsdMObservationError, match="insufficient unreserved"):
        journal.submit_limit(client_id)
    assert not any(method in {"POST", "DELETE"} for method, _, _ in requests)
    venue.available = "100"
    with pytest.raises(ccxt.RequestTimeout):
        journal.submit_limit(client_id)
    resumed = UsdMGridJournal(path, config, SYMBOL, margin_admission=cash, enable_leo_mainnet=True)
    assert resumed.submit_limit(client_id).status == "NEW"
    report(venue, root, 569, "PARTIALLY_FILLED", "0.18", [(99111, "0.18")])
    venue.position = venue.wallet_position = "0.18"
    assert resumed.reconcile(client_id).executed == D("0.18")
    route.close()
    reduction_id = "leo-" + "3" * 28
    resumed.record_intent({**intent(reduction_id, "SELL", "0.18"), "timeInForce": "GTX"})
    with pytest.raises(ccxt.RequestTimeout):
        resumed.submit_limit(reduction_id)
    assert resumed.submit_limit(reduction_id).reserved_reduction == D("0.18")
    assert resumed.cancel_limit(client_id, requested_at_ms=1700000000100).status == "CANCELED"
    assert resumed.cancel_limit(client_id).status == "CANCELED"
    assert ledger.pending_client_id("leo", SYMBOL) is None
    writes = [(method, path, fields) for method, path, fields in requests if method != "GET"]
    assert [(method, path) for method, path, _ in writes] == [
        ("POST", "/fapi/v1/order"), ("POST", "/fapi/v1/order"), ("DELETE", "/fapi/v1/order"),
    ]
    assert writes[0][2]["newClientOrderId"] == client_id
    assert writes[1][2]["newClientOrderId"] == reduction_id
    assert writes[1][2]["reduceOnly"] == "true"
    assert writes[2][2] == {"symbol": SYMBOL, "orderId": "569"}


@pytest.mark.parametrize("balance_latency_ms, claim_latency_ms", [(499, 0), (500, 0), (499, 1)])
def test_leo_checks_submit_deadline_after_signed_balance(tmp_path, monkeypatch, balance_latency_ms, claim_latency_ms):
    from src.trading.connectors.binance import usdm_grid_journal

    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    venue.available = "100"
    wallet = margin_account_scope("mainnet", "mainnet-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", wallet, "mainnet")
    admission = GridMarginAdmission(ledger, lambda _: D("0.10"))
    journal = UsdMGridJournal(tmp_path / "grid.sqlite3", config, SYMBOL, enable_leo_mainnet=True,
                             margin_admission=admission)
    client_id = "leo-" + "6" * 28
    current = 1796402700600
    deadline = current + 500
    real_fetch = ccxt.binanceusdm.fetch
    real_reserve = ledger.reserve
    balance_reads = 0

    def slow_balance_fetch(client, url, *args, **kwargs):
        nonlocal current, balance_reads
        response = real_fetch(client, url, *args, **kwargs)
        if urlsplit(url).path == "/fapi/v3/balance":
            balance_reads += 1
            if balance_reads == 2:  # The second balance read runs under reservation admission.
                current += balance_latency_ms
        return response

    def slow_claim(*args, **kwargs):
        nonlocal current
        result = real_reserve(*args, **kwargs)
        current += claim_latency_ms
        return result

    monkeypatch.setattr(ccxt.binanceusdm, "fetch", slow_balance_fetch)
    monkeypatch.setattr(usdm_grid_journal, "time_ns", lambda: current * 1_000_000)
    monkeypatch.setattr(ledger, "reserve", slow_claim)
    journal.record_intent({**intent(client_id, "BUY", "0.55"), "timeInForce": "GTC"},
                          strategy_state={"runtime_expiry_ms": str(deadline)})
    with ledger.hold_incumbent_hype_route():
        if balance_latency_ms + claim_latency_ms < 500:
            with pytest.raises(ccxt.RequestTimeout):
                journal.submit_limit(client_id)
            assert ledger.pending_client_id("leo", SYMBOL) == client_id
            assert [params["newClientOrderId"] for method, _, params in requests if method == "POST"] == [client_id]
        elif balance_latency_ms == 500:
            with pytest.raises(UsdMObservationError, match="expired before the mainnet submission"):
                journal.submit_limit(client_id)
            assert ledger.pending_client_id("leo", SYMBOL) is None
            assert journal.order(client_id).status == "UNKNOWN"
            assert not any(method == "POST" for method, _, _ in requests)
            journal.abandon_unsent(client_id, expired_at_ms=current)
            assert journal.order(client_id).strategy_state["runtime_expired_unsent"] == "true"
        else:
            expired = journal.submit_limit(client_id)
            assert expired.released and expired.status == "UNSENT_EXPIRED"
            assert expired.strategy_state["runtime_expired_unsent"] == "true"
            assert ledger.pending_client_id("leo", SYMBOL) is None
            assert not any(method == "POST" for method, _, _ in requests)


@pytest.mark.parametrize("error_code", [-5022, -5021, -1007])
def test_only_confirmed_post_only_rejection_releases_order(tmp_path, monkeypatch, error_code):
    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    venue.new_order_error = error_code
    wallet = margin_account_scope("mainnet", "mainnet-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", wallet, "mainnet")
    admission = GridMarginAdmission(ledger, lambda _: D("0.10"))
    path = tmp_path / "grid.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL, enable_leo_mainnet=True, margin_admission=admission)
    client_id = "leo-" + "6" * 28
    journal.record_intent({**intent(client_id, "BUY", "0.55"), "timeInForce": "GTX"})
    with ledger.hold_incumbent_hype_route():
        if error_code != -5022:
            with pytest.raises(ccxt.BaseError):
                journal.submit_limit(client_id)
            assert journal.order(client_id).status == "SUBMITTING"
            assert ledger.pending_client_id("leo", SYMBOL) == client_id
            return

        rejected = journal.submit_limit(client_id)
        assert rejected.released and rejected.status == "REJECTED"
        assert rejected.broker_order_id is None and rejected.executed == D("0")
        assert rejected.strategy_state["binance_rejection_code"] == "-5022"
        assert ledger.pending_client_id("leo", SYMBOL) is None

        reopened = UsdMGridJournal(path, config, SYMBOL, enable_leo_mainnet=True, margin_admission=admission)
        assert reopened.recover_pending_orders() == ()
        assert reopened.submit_limit(client_id) == rejected
        next_id = "leo-" + "8" * 28
        reopened.record_intent({**intent(next_id, "BUY", "0.55"), "timeInForce": "GTX"})
        venue.new_order_error = None
        with pytest.raises(ccxt.RequestTimeout):
            reopened.submit_limit(next_id)
    assert [params["newClientOrderId"] for method, _, params in requests if method == "POST"] == [client_id, next_id]


def test_hype_route_releases_on_incumbent_process_exit(tmp_path):
    path = tmp_path / "mainnet-wallet.sqlite3"
    ledger = UsdMSharedMarginReservations(path, "wallet", "mainnet")
    assert not ledger.incumbent_hype_route_active()
    script = """
from pathlib import Path
import sys
from src.trading.connectors.binance.usdm_margin_reservations import UsdMSharedMarginReservations
with UsdMSharedMarginReservations(Path(sys.argv[1]), 'wallet', 'mainnet').hold_incumbent_hype_route():
    print('held', flush=True)
    sys.stdin.read(1)
"""
    child_env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    with subprocess.Popen([sys.executable, "-c", script, str(path)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, env=child_env) as worker:
        try:
            assert select([worker.stdout], [], [], 5)[0]
            assert worker.stdout.readline().strip() == "held"
            assert ledger.incumbent_hype_route_active()
            with pytest.raises(UsdMObservationError, match="Another worker"):
                with ledger.hold_incumbent_hype_route():
                    pytest.fail("The second incumbent took the active route")
        finally:
            worker.kill()
            worker.wait(timeout=5)
    assert not ledger.incumbent_hype_route_active()
    with ledger.hold_incumbent_hype_route():
        assert ledger.incumbent_hype_route_active()


@pytest.mark.parametrize(("available", "floor", "cap", "read_reserve", "message"), [
    ("100", D("95"), D("100"), None, "reserved NFI margin"),
    ("100", D("0"), D("10"), None, "HYPEUSDT notional budget"),
    ("100", D("0"), D("100"), lambda: D("95"), "reserved NFI margin"),
    ("100", D("0"), D("100"), lambda: None, "No verified current NFI"),
    ("-1", D("0"), D("100"), None, "negative available margin"),
])
def test_leo_budget_rejection_leaves_wallet_available_to_incumbent(
    tmp_path, monkeypatch, available, floor, cap, read_reserve, message,
):
    _, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    venue.available = available
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3",
                                         margin_account_scope("mainnet", "mainnet-shared-venue-alias"), "mainnet")
    ledger.reserve("existing-nfi", "incumbent", "ETHUSDT", D("5"), lambda: D("100"))
    admission = GridMarginAdmission(
        ledger, lambda _: D("0.10"), floor, cap, read_incumbent_reserve=read_reserve,
    )
    journal = UsdMGridJournal(tmp_path / "grid.sqlite3", config, SYMBOL, enable_leo_mainnet=True,
                             margin_admission=admission)
    client_id = "leo-" + "7" * 28
    journal.record_intent({**intent(client_id, "BUY", "0.55"), "timeInForce": "GTX"})
    with ledger.hold_incumbent_hype_route(), pytest.raises(UsdMEntryBudgetExceeded, match=message):
        journal.submit_limit(client_id)
    assert journal.order(client_id).status == "UNSENT_EXPIRED"
    assert ledger.pending_client_id("leo", SYMBOL) is None
    assert not any(method in {"POST", "DELETE"} for method, _, _ in requests)
    assert ledger.reserve("new-nfi", "incumbent", "SOLUSDT", D("95"), lambda: D("100"))


def test_working_leo_buy_returns_margin_only_after_signed_cancel_and_balance(tmp_path, monkeypatch):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    from leo_runtime import LeoVenueRuntime, QuoteWindow

    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    scope = margin_account_scope("mainnet", "mainnet-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", scope, "mainnet")
    now, reserve = 1796507100600, D("40")
    monkeypatch.setattr("src.trading.connectors.binance.usdm_grid_journal.time_ns", lambda: now * 1_000_000)
    admission = GridMarginAdmission(ledger, lambda _: D("4"), read_incumbent_reserve=lambda: reserve)
    journal = UsdMGridJournal(tmp_path / "grid.sqlite3", config, SYMBOL, margin_admission=admission, enable_leo_mainnet=True)
    client_id = "leo-" + "9" * 28
    journal.record_intent(
        {**intent(client_id, "BUY", "0.55"), "timeInForce": "GTX"},
        strategy_state={"runtime_expiry_ms": str(now + 600_000)},
    )
    runtime = LeoVenueRuntime(
        journal, {}, lambda: D("100"), clock=lambda: now,
        working_buy_margin=(
            admission.incumbent_reserve,
            lambda: sdk.read_usdm_shared_margin_balance(config, scope, allow_negative=True),
        ),
    )
    with ledger.hold_incumbent_hype_route():
        with pytest.raises(ccxt.RequestTimeout):
            journal.submit_limit(client_id)
        venue.available = "45"
        assert runtime.tick(now, QuoteWindow()) == "holding_entry"
        assert ledger.pending_client_id("leo", SYMBOL) == client_id
        # No floor change inside the same review window. Check the next boundary.
        venue.available = "-1"
        now += 300_000
        assert runtime.tick(now, QuoteWindow()) == "canceled_buy_for_nfi_reserve"
        assert journal.order(client_id).status == "CANCELED"
        assert ledger.pending_client_id("leo", SYMBOL) == client_id
        assert len([row for method, _, row in requests if method == "DELETE"]) == 1
        venue.available = "100"
        journal.recover_pending_orders()
        assert ledger.pending_client_id("leo", SYMBOL) is None
        assert ledger.reserve("nfi-priority", "incumbent", "BTCUSDT", D("100"), lambda: D(venue.available))


@pytest.mark.parametrize(("remaining", "legacy_stage"), [
    ("0.55", False), ("0.20", False), ("0", False), ("0", True),
])
def test_leo_restart_checks_staged_add_after_take_profit(
    tmp_path, monkeypatch, remaining, legacy_stage,
):
    import src.trading.connectors.binance.usdm_grid_journal as grid_module

    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    from leo_binance_demo_grid import stage_demo_intent
    from leo_partial_signal_engine import SignalEngine
    from leo_runtime import LeoVenueRuntime, QuoteWindow

    now = 1700000001000
    monkeypatch.setattr(grid_module, "time_ns", lambda: now * 1_000_000)
    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    ledger = UsdMSharedMarginReservations(
        tmp_path / "margin.sqlite3", margin_account_scope("mainnet", "mainnet-shared-venue-alias"), "mainnet",
    )
    admission = GridMarginAdmission(ledger, lambda _: D("5"))
    path = tmp_path / "grid.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL, margin_admission=admission, enable_leo_mainnet=True)
    root = {**intent("leo-" + "1" * 28, "BUY", "0.55"), "timeInForce": "GTX"}
    take = {**intent("leo-" + "2" * 28, "SELL", "0.55"), "timeInForce": "GTX"}
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    with ledger.hold_incumbent_hype_route():
        for fields, order_id in ((root, 569), (take, 570)):
            journal.record_intent(fields)
            with pytest.raises(ccxt.RequestTimeout):
                journal.submit_limit(fields["newClientOrderId"])
            if fields is root:
                report(venue, root, order_id, "FILLED", "0.55", [(11, "0.55")])
                venue.position = venue.wallet_position = "0.55"
            journal.reconcile(fields["newClientOrderId"])
        portfolio = journal.startup()
        if legacy_stage:
            add = journal.record_intent(
                {**intent("leo-" + "3" * 28, "BUY", "0.77"), "timeInForce": "GTX"},
                strategy_state={"phase": "resting", "runtime_expiry_ms": str(now + 10000),
                                "runtime_decision_ms": str(now)},
            )
        else:
            add = stage_demo_intent(
                journal, SignalEngine(), {"target_quantity": 1.32, "limit_price": 59.10}, portfolio, filters,
                role="primary", decision_ms=now, order_sequence=0, namespace="staged-add-before-restart",
                runtime_expiry_ms=now + 10000,
            )
            assert add.strategy_state["runtime_entry_inventory"] == "0.55"
        add_id = add.intent["newClientOrderId"]
        if remaining != "0.55":
            filled = str(D("0.55") - D(remaining))
            status = "FILLED" if remaining == "0" else "PARTIALLY_FILLED"
            report(venue, take, 570, status, filled, [(12, filled)])
            venue.trades[570][0]["time"] = now + 1
            venue.position = venue.wallet_position = remaining
        now += 2
        restarted = UsdMGridJournal(path, config, SYMBOL, margin_admission=admission, enable_leo_mainnet=True)
        runtime = LeoVenueRuntime(restarted, filters, lambda: D("100"), clock=lambda: now)
        if remaining != "0.55":
            assert runtime.tick(now, QuoteWindow()) == "expired_unsent"
            assert restarted.order(add_id).released
            assert ledger.pending_client_id("leo", SYMBOL) is None
            assert [row["newClientOrderId"] for method, _, row in requests if method == "POST"] == [
                root["newClientOrderId"], take["newClientOrderId"],
            ]
        else:
            with pytest.raises(ccxt.RequestTimeout):
                runtime.tick(now, QuoteWindow())
            assert [row["newClientOrderId"] for method, _, row in requests if method == "POST"][-1] == add_id


@pytest.mark.parametrize("available_after_entry", ["100", "-1"])
def test_leo_requires_signed_isolation_and_keeps_reductions_available(
    tmp_path, monkeypatch, available_after_entry,
):
    ccxt, venue, config, requests = _signed_venue(monkeypatch, demo=False)
    venue.available = "100"
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3",
                                         margin_account_scope("mainnet", "mainnet-shared-venue-alias"), "mainnet")
    admission = GridMarginAdmission(ledger, lambda _: D("0.10"), reserve_for_incumbent_usdt=D("10"),
                                    max_position_notional_usdt=D("100"), margin_type="ISOLATED")
    journal = UsdMGridJournal(tmp_path / "grid.sqlite3", config, SYMBOL, margin_admission=admission,
                             enable_leo_mainnet=True)
    with ledger.hold_incumbent_hype_route():
        for n, margin_type, auto_add, expected in ((1, "CROSSED", False, "ISOLATED margin"),
                                                  (2, "ISOLATED", True, "automatic margin"),
                                                  (3, "ISOLATED", None, "automatic margin")):
            venue.margin_type, venue.auto_add_margin = margin_type, auto_add
            client_id = "leo-" + str(n) * 28
            journal.record_intent({**intent(client_id, "BUY", "0.55"), "timeInForce": "GTX"})
            with pytest.raises(UsdMEntryBudgetExceeded, match=expected):
                journal.submit_limit(client_id)
            assert journal.order(client_id).released
        assert not any(method == "POST" for method, _, _ in requests)
        venue.auto_add_margin = False
        client_id = "leo-" + "4" * 28
        root = {**intent(client_id, "BUY", "0.55"), "timeInForce": "GTX"}
        journal.record_intent(root)
        with pytest.raises(ccxt.RequestTimeout):
            journal.submit_limit(client_id)
        report(venue, root, 569, "FILLED", "0.55", [(99111, "0.55")])
        venue.position = venue.wallet_position = "0.55"
        assert journal.reconcile(client_id).executed == D("0.55")
    venue.auto_add_margin = True
    venue.available = available_after_entry
    reduce_id = "leo-" + "5" * 28
    journal.record_intent({**intent(reduce_id, "SELL", "0.55"), "timeInForce": "GTX"})
    with pytest.raises(ccxt.RequestTimeout):
        journal.submit_limit(reduce_id)
    assert journal.submit_limit(reduce_id).reserved_reduction == D("0.55")
    writes = [fields for method, _, fields in requests if method == "POST"]
    assert [fields["newClientOrderId"] for fields in writes] == [client_id, reduce_id]
    assert writes[1]["reduceOnly"] == "true"


@pytest.mark.parametrize("scenario", ["on_time", "late_transport", "late_event", "still_open", "previous_gate", "conflict"])
def test_leo_root_requires_the_exact_completed_minute_available_at_its_decision(monkeypatch, scenario):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_partial_signal_engine import SignalEngine
    from leo_runtime import BookQuote, ClosedMinute, QuoteWindow, native_root

    boundary = 1796402700000
    decision = boundary + 600
    bar_boundary = boundary - 60000 if scenario == "previous_gate" else boundary
    received = bar_boundary + (601 if scenario == "late_transport" else 70)
    event = bar_boundary + (601 if scenario == "late_event" else 3)
    payload = {"e": "kline", "s": SYMBOL, "E": event,
               "k": {"i": "1m", "t": bar_boundary - 60000, "T": bar_boundary - 1,
                     "c": "59.500", "x": scenario != "still_open"}}
    window = QuoteWindow()
    closed = ClosedMinute.parse(payload, received)
    window.add_minute(closed)
    if scenario == "conflict":
        window.add_minute(replace(closed, close=D("59.501")))
        window.add_minute(closed)
    at = BookQuote(decision - 1, 5, D("60.000"), D("60.001"))
    clock, request = native_root(SignalEngine(), boundary, window.minute, at, D("200"))
    assert clock == decision
    if scenario == "on_time":
        assert request["limit_price"] == 59.499
        assert request["root_quote_receipt"]["minute_received_ms"] == str(received)
    else:
        assert request is None


@pytest.mark.parametrize(("trade_offset", "event_offset", "receipt_offset", "available"), [
    (-35, -22, -20, True),
    (-3100, -3000, -1000, False),
    (-50, 4, -3, False),
    (-1, 0, 1, False),
])
def test_leo_requires_a_fresh_ask_on_both_venue_clocks_and_receipt(monkeypatch, trade_offset, event_offset,
                                                               receipt_offset, available):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_partial_signal_engine import SignalEngine
    from leo_runtime import BookQuote, ClosedMinute, QuoteWindow, native_root

    boundary = 1796402700000
    decision = boundary + 600
    payload = {"e": "bookTicker", "s": SYMBOL, "u": 5, "b": "59.498", "a": "59.499",
               "T": decision + trade_offset, "E": decision + event_offset}
    parsed = BookQuote.parse(payload, decision + receipt_offset)
    window = QuoteWindow()
    window.add(parsed)
    ask = window.at(decision)
    assert (ask is not None) == available
    closed = ClosedMinute(boundary, boundary + 80, boundary + 100, D("59.500"))
    _, request = native_root(SignalEngine(), boundary, closed, ask, D("200"))
    if available:
        assert request["execution"] == "aggressive"
        assert request["root_quote_receipt"]["ask_transaction_ms"] == str(payload["T"])
        assert request["root_quote_receipt"]["ask_event_ms"] == str(payload["E"])
    else:
        assert request is None


@pytest.mark.parametrize("scenario", ["adjacent", "gap", "reconnect", "late", "non_market", "confirmed", "conflict",
                                      "different_trade_id"])
def test_leo_uses_trade_boundary_only_when_market_trades_are_causally_adjacent(monkeypatch, scenario):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_partial_signal_engine import SignalEngine
    from leo_runtime import BookQuote, ClosedMinute, PublicTrade, QuoteWindow, native_root

    boundary = 1796402700000
    decision = boundary + 600
    book = BookQuote(boundary + 500, 5, D("60.000"), D("60.001"))
    previous = {"e": "trade", "s": SYMBOL, "t": 44, "T": boundary - 12, "E": boundary - 10,
                "p": "59.500", "X": "MARKET"}
    current = {**previous, "t": 46 if scenario == "gap" else 45, "T": boundary + 3,
               "E": boundary + 4, "p": "59.600", "X": "ADL" if scenario == "non_market" else "MARKET"}
    window = QuoteWindow()
    window.add_trade(PublicTrade.parse(previous, boundary + 30))
    if scenario == "reconnect":
        window.reset_trade_continuity()
    window.add_trade(PublicTrade.parse(current, boundary + (601 if scenario == "late" else 70)))
    if scenario in {"confirmed", "conflict", "different_trade_id"}:
        official = D("59.501") if scenario == "conflict" else D("59.500")
        last_trade_id = 46 if scenario == "different_trade_id" else 44
        window.add_minute(ClosedMinute(boundary, boundary + 80, boundary + 100, official,
                                       closing_trade_id=last_trade_id))

    closed = window.closed_at(boundary, decision)
    clock, request = native_root(SignalEngine(), boundary, closed, book, D("200"))
    assert clock == decision
    if scenario not in {"adjacent", "confirmed"}:
        assert request is None
    else:
        assert request["limit_price"] == 59.499
        evidence = request["root_quote_receipt"]
        if scenario == "confirmed":
            assert evidence["source"] == "closed_trade_minute"
        else:
            assert evidence["source"] == "adjacent_public_trades"
            assert evidence["previous_trade_id"] == "44"
            assert evidence["next_trade_id"] == "45"
            assert evidence["minute_received_ms"] == str(boundary + 70)


def test_leo_accepts_the_exchange_candle_close_for_an_empty_minute(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_runtime import ClosedMinute

    boundary = 1796402700000
    payload = {"e": "kline", "s": SYMBOL, "E": boundary + 1,
               "k": {"i": "1m", "t": boundary - 60_000, "T": boundary - 1,
                     "c": "59.500", "x": True, "L": -1, "n": 0}}
    minute = ClosedMinute.parse(payload, boundary + 45)
    assert minute.available_at(boundary, boundary + 600)
    assert minute.close == D("59.500") and minute.closing_trade_id is None


@pytest.mark.parametrize(("cash_budget", "add_capacity", "root_size", "add_size"), [
    (None, None, "0.13", "0.18"),
    (D("200"), None, "0.13", "0.18"),
    (D("120"), None, None, None),
    (None, D("0.25"), "0.13", "0.18"),
    (None, D("0.119"), "0.13", "0.11"),
    (None, D("0.089"), "0.13", "0.11"),
])
def test_leo_runtime_uses_closed_minute_then_repairs_and_advances_the_grid(
    tmp_path, monkeypatch, demo, cash_budget, add_capacity, root_size, add_size,
):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    from leo_grid_budget import BudgetedLeoSignalEngine
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow
    from leo_partial_signal_engine import SignalEngine

    ccxt, venue, config, requests = demo
    journal = UsdMGridJournal(tmp_path / "runtime.sqlite3", config, SYMBOL)
    boundary = 1796402700000
    current = boundary + 600
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    def signal_engine():
        if cash_budget is None:
            return SignalEngine()
        return BudgetedLeoSignalEngine(lambda: cash_budget, D("0.0005"), D("5"))

    def affordable_add(price):
        assert price == D("59.099")  # The original entry and take-profit bypass the add cap.
        return add_capacity

    sizing = affordable_add if add_capacity is not None else None
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current,
                              new_signal_engine=signal_engine, affordable_add_quantity=sizing)
    window = QuoteWindow()
    assert runtime.tick(current, window) == "awaiting_causal_quote"
    assert not any(method == "POST" for method, _, _ in requests)
    window.add(BookQuote(boundary - 1, 1, D("70.000"), D("70.001")))
    assert runtime.tick(current, window) == "awaiting_causal_quote"
    window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    window.add(BookQuote(current + 1, 2, D("59.000"), D("59.001")))
    if root_size is None:
        assert runtime.tick(current, window) == "no_native_root"
        assert not any(method == "POST" for method, _, _ in requests)
        return
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    posted = [fields for method, _, fields in requests if method == "POST"]
    assert len(posted) == 1 and posted[0]["price"] == "59.999" and posted[0]["timeInForce"] == "GTX"
    root = posted[0]
    assert root["side"] == "BUY" and root["quantity"] == root_size
    receipt = journal.order(root["newClientOrderId"]).strategy_state
    assert receipt["root_quote_source"] == "closed_trade_minute"
    assert receipt["root_quote_reference_close"] == "60.000"
    assert receipt["root_quote_minute_received_ms"] == str(boundary + 80)
    assert receipt["root_quote_decision_ask"] == "70.001"
    assert receipt["root_quote_ask_update_id"] == "1"
    report(venue, root, 569, "FILLED", root["quantity"], [(1, root["quantity"])])
    venue.position = root["quantity"]
    venue.entry_price = root["price"]
    venue.trades[569][0]["time"] = current + 1
    current += 100
    assert runtime.tick(current, window) == "awaiting_native_activation"
    assert runtime.next_activation_ms == current + 1
    assert [fields["side"] for method, _, fields in requests if method == "POST"] == ["BUY"]
    current += 1
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    assert [fields["side"] for method, _, fields in requests if method == "POST"] == ["BUY", "SELL"]

    journal = UsdMGridJournal(tmp_path / "runtime.sqlite3", config, SYMBOL)
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current,
                              new_signal_engine=signal_engine, affordable_add_quantity=sizing)
    current += 570
    assert runtime.tick(current, window) == "awaiting_native_activation"
    assert runtime.next_activation_ms == current + 2
    assert [fields["side"] for method, _, fields in requests if method == "POST"] == ["BUY", "SELL"]
    current += 2
    if add_capacity == D("0.089"):
        assert runtime.tick(current, window) == "grid_add_below_funded_minimum"
        assert runtime.tick(current + 500, window) == "holding_grid"
        assert sum(method == "POST" for method, _, _ in requests) == 2
        add_capacity = D("0.119")
        current = runtime.increases_after_ms
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    posted = [fields for method, _, fields in requests if method == "POST"]
    assert [fields["side"] for fields in posted] == ["BUY", "SELL", "BUY"]
    assert posted[1]["reduceOnly"] == "true" and posted[1]["quantity"] == root["quantity"]
    assert posted[2]["price"] == "59.099" and posted[2]["quantity"] == add_size
    assert journal.order(posted[2]["newClientOrderId"]).intent["quantity"] == add_size
    assert runtime.tick(current + 1000, window) == "holding_grid"
    assert sum(method == "POST" for method, _, _ in requests) == 3
    runtime.entries_paused = True
    venue.demo_cancel_execution = None
    assert runtime.tick(current + 2000, window) == "canceled_buy"
    assert runtime.tick(current + 3000, window) == "holding_grid"
    assert sum(method == "POST" for method, _, _ in requests) == 3


@pytest.mark.parametrize("status", ["NEW", "PARTIALLY_FILLED", "FILLED"])
def test_leo_first_reduction_wakes_from_fill_reconciled_during_submit(tmp_path, monkeypatch, demo, status):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow

    ccxt, venue, config, requests = demo
    journal = UsdMGridJournal(tmp_path / "runtime.sqlite3", config, SYMBOL)
    boundary = 1796402700000
    current = boundary + 600
    fill_time = current + 1
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current)
    quotes = QuoteWindow()
    quotes.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    quotes.add(BookQuote(current - 1, 1, D("60.000"), D("60.001")))

    def respond(fields):
        nonlocal current
        filled = {"NEW": "0", "PARTIALLY_FILLED": "0.08", "FILLED": fields["quantity"]}[status]
        report(venue, fields, 569, status, filled, [(1, filled)] if D(filled) else [])
        if D(filled):
            venue.trades[569][0]["time"] = fill_time
            venue.position, venue.entry_price = filled, fields["price"]
        current = fill_time + 10
        return {"orderId": 569}

    venue.new_order_receipt = respond
    assert runtime.tick(current, quotes) == "submitted_primary"
    assert runtime.next_order_check_ms == (boundary + 300_600 if status == "NEW" else current)
    assert [fields["side"] for method, _, fields in requests if method == "POST"] == ["BUY"]
    if status != "NEW":
        assert runtime.tick(current, quotes) == "awaiting_native_activation"
        assert runtime.next_activation_ms == fill_time + 100
        current = runtime.next_activation_ms
        venue.new_order_receipt = None
        with pytest.raises(ccxt.RequestTimeout):
            runtime.tick(current, quotes)
        _, reduction = [fields for method, _, fields in requests if method == "POST"]
        assert (reduction["side"], reduction["reduceOnly"], reduction["quantity"]) == (
            "SELL", "true", venue.position,
        )


def test_leo_runtime_retains_trade_close_proof_after_lost_acknowledgement(tmp_path, monkeypatch, demo):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_runtime import BookQuote, LeoVenueRuntime, PublicTrade, QuoteWindow

    ccxt, _, config, requests = demo
    database = tmp_path / "trade-proof.sqlite3"
    journal = UsdMGridJournal(database, config, SYMBOL)
    boundary = 1796402700000
    current = boundary + 600
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current)
    quotes = QuoteWindow()
    quotes.add(BookQuote.parse({"e": "bookTicker", "s": SYMBOL, "u": 1, "b": "59.998", "a": "59.999",
                               "T": current - 20, "E": current - 18}, current - 5))
    quotes.add_trade(PublicTrade(21, boundary - 3, boundary - 2, boundary + 10, D("60.000"), True))
    quotes.add_trade(PublicTrade(22, boundary + 1, boundary + 2, boundary + 20, D("59.998"), True))

    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, quotes)
    posted, = [fields for method, _, fields in requests if method == "POST"]
    restored = UsdMGridJournal(database, config, SYMBOL).order(posted["newClientOrderId"])
    assert restored.status == "SUBMITTING" and restored.intent["price"] == "59.999"
    assert restored.strategy_state["root_quote_source"] == "adjacent_public_trades"
    assert restored.strategy_state["root_quote_previous_trade_id"] == "21"
    assert restored.strategy_state["root_quote_next_trade_id"] == "22"
    assert restored.strategy_state["root_quote_ask_transaction_ms"] == str(current - 20)
    assert restored.strategy_state["root_quote_ask_event_ms"] == str(current - 18)
    assert restored.strategy_state["phase"] == "aggressive_root"


@pytest.mark.parametrize("close_after_gate_ms", [0, 1])
def test_leo_rearms_only_if_flat_at_the_original_decision(tmp_path, monkeypatch, demo, close_after_gate_ms):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow

    ccxt, venue, config, requests = demo
    journal = UsdMGridJournal(tmp_path / "rearm.sqlite3", config, SYMBOL)
    boundary = 1796402700000
    decision = boundary + 600
    current = decision + 200
    opened = intent("previous-buy", "BUY", "0.13")
    journal.record_intent(opened, known_order_id=101)
    report(venue, opened, 101, "FILLED", "0.13", [(1, "0.13")])
    venue.trades[101][0]["time"] = boundary - 300_000
    journal.reconcile("previous-buy")
    reduced = intent("previous-exit", "SELL", "0.13")
    journal.record_intent(reduced, known_order_id=102)
    report(venue, reduced, 102, "FILLED", "0.13", [(2, "0.13")])
    venue.trades[102][0]["time"] = decision + close_after_gate_ms
    journal.reconcile("previous-exit")

    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current)
    window = QuoteWindow()
    window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    window.add(BookQuote(boundary - 1, 1, D("60.000"), D("60.001")))
    window.add(BookQuote(decision - 1, 2, D("60.000"), D("60.001")))
    if close_after_gate_ms:
        assert runtime.tick(current, window) == "awaiting_native_boundary"
        assert not any(method == "POST" for method, _, _ in requests)
        boundary += 300_000
        current = boundary + 600
        window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("61.000")))
        window.add(BookQuote(current - 1, 4, D("61.000"), D("61.001")))

    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    posted, = [fields for method, _, fields in requests if method == "POST"]
    assert posted["price"] == ("60.999" if close_after_gate_ms else "59.999")


@pytest.mark.parametrize("filled_while_canceling", [False, True])
def test_leo_passive_root_wakes_on_next_gate_after_signed_cancel(
    tmp_path, monkeypatch, demo, filled_while_canceling,
):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow

    ccxt, venue, config, requests = demo
    venue.demo_cancel_execution = None
    journal = UsdMGridJournal(tmp_path / "passive-roll.sqlite3", config, SYMBOL)
    boundary = 1796426400000
    current = boundary + 600
    next_boundary = boundary + 300_000
    deadline = next_boundary + 600
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("900"), clock=lambda: current)
    window = QuoteWindow()
    window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("61.512")))
    window.add(BookQuote(current - 1, 1, D("61.518"), D("61.519")))
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    initial, = [fields for method, _, fields in requests if method == "POST"]
    assert initial["price"] == "61.511" and initial["timeInForce"] == "GTX"
    assert runtime.next_order_check_ms == deadline

    cancel = journal.cancel_limit
    if filled_while_canceling:
        def cancel_with_fill(client_id, *, requested_at_ms):
            report(venue, initial, 569, "FILLED", initial["quantity"], [(3, initial["quantity"])])
            venue.trades[569][0]["time"] = requested_at_ms
            venue.position, venue.entry_price = initial["quantity"], initial["price"]
            return cancel(client_id, requested_at_ms=requested_at_ms)

        monkeypatch.setattr(journal, "cancel_limit", cancel_with_fill)

    current = next_boundary + 590
    window.add_minute(ClosedMinute(next_boundary, next_boundary + 1, next_boundary + 80, D("62.084")))
    window.add(BookQuote(current, 2, D("62.088"), D("62.089")))
    assert runtime.tick(current, window) == "holding_entry"
    assert runtime.next_order_check_ms == deadline
    current = deadline
    assert runtime.tick(current, window) == "canceled_buy"
    assert runtime.next_order_check_ms == deadline
    if filled_while_canceling:
        assert runtime.tick(current, window) == "awaiting_native_activation"
        assert [fields["side"] for method, _, fields in requests if method == "POST"] == ["BUY"]
    else:
        with pytest.raises(ccxt.RequestTimeout):
            runtime.tick(current, window)
        first, successor = [fields for method, _, fields in requests if method == "POST"]
        assert successor["price"] == "62.083" and successor["timeInForce"] == "GTX"
        assert first["newClientOrderId"] != successor["newClientOrderId"]
        assert sum(method == "DELETE" for method, _, _ in requests) == 1


@pytest.mark.parametrize("scenario", ["normal", "rejected", "exit_before_restart", "exit_before_send", "expiry"])
def test_leo_runtime_reuses_price_and_depth_on_aggressive_root_fallback(tmp_path, monkeypatch, demo, scenario):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_binance_order_preflight import leo_client_order_id
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow
    from src.trading.connectors.binance import usdm_grid_journal

    ccxt, venue, config, requests = demo
    venue.demo_cancel_execution = None
    path = tmp_path / "runtime.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL)
    boundary = 1796402700000
    current = boundary + 600
    monkeypatch.setattr(usdm_grid_journal, "time_ns", lambda: current * 1_000_000)
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current)
    window = QuoteWindow()
    window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    window.add(BookQuote(boundary - 1, 1, D("60.000"), D("60.001")))
    window.add(BookQuote(current - 1, 2, D("59.996"), D("59.997")))
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    assert runtime.next_order_check_ms == boundary + 1100
    root, = [fields for method, _, fields in requests if method == "POST"]
    assert (root["timeInForce"], root["quantity"], root["price"]) == ("GTC", "0.13", "59.999")
    report(venue, root, 569, "PARTIALLY_FILLED", "0.04", [(1, "0.04")])
    venue.position, venue.entry_price = "0.04", root["price"]
    venue.trades[569][0]["time"] = current + 1
    current = boundary + 1100
    assert runtime.tick(current, window) == "canceled_buy"
    assert runtime.next_order_check_ms == current
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    if scenario == "normal":
        with pytest.raises(ccxt.RequestTimeout):
            runtime.tick(current, window)
    else:
        venue.new_order_error = -5022
        assert runtime.tick(current, window) == "post_only_rejected"
        _, cover, rejected = [fields for method, _, fields in requests if method == "POST"]
        rejected_id = rejected["newClientOrderId"]
        assert rejected["quantity"] == "0.09" and rejected["price"] == root["price"]
        assert runtime.tick(current, window) == "awaiting_passive_root_book"
        assert len([fields for method, _, fields in requests if method == "POST"]) == 3
        current += 1
        window.add(BookQuote(current, 3, D("60.000"), D("60.001")))
        venue.new_order_error = None
        if scenario == "expiry":
            current = int(journal.order(rejected_id).strategy_state["runtime_expiry_ms"])
            with pytest.raises(ccxt.RequestTimeout):
                runtime.tick(current, window)
            dca = [fields for method, _, fields in requests if method == "POST"][-1]
            assert (dca["price"], dca["quantity"]) == ("59.099", "0.18")
            return
        if scenario in {"exit_before_restart", "exit_before_send"}:
            with monkeypatch.context() as interrupted:
                def stop_before_network(_client):
                    raise RuntimeError("stopped after durable staging")

                interrupted.setattr(journal, "submit_limit", stop_before_network)
                with pytest.raises(RuntimeError, match="durable staging"):
                    runtime.tick(current, window)
            successor = leo_client_order_id(rejected_id + ":passive-retry", 0)
            assert journal.order(successor).strategy_state["retry_reduction_client_id"] == cover["newClientOrderId"]
            current += 1
            report(venue, cover, 570, "FILLED", "0.04", [(3, "0.04")])
            venue.trades[570][0]["time"] = current
            venue.position = "0"
            journal = UsdMGridJournal(path, config, SYMBOL)
            if scenario == "exit_before_restart":
                runtime = LeoVenueRuntime(journal, filters, lambda: D("999"), clock=lambda: current)
                assert runtime.tick(current, QuoteWindow()) == "stale_passive_continuation"
            else:
                journal.reconcile(cover["newClientOrderId"])
                assert journal.submit_limit(successor).status == "UNSENT_EXPIRED"
            assert journal.order(successor).released
            assert len([fields for method, _, fields in requests if method == "POST"]) == 3
            return
        with pytest.raises(ccxt.RequestTimeout):
            runtime.tick(current, window)
    posted = [fields for method, _, fields in requests if method == "POST"]
    opening_sides = ["BUY", "SELL", "BUY"] + (["BUY"] if scenario == "rejected" else [])
    assert [fields["side"] for fields in posted] == opening_sides
    continuation = posted[-1]
    assert (continuation["timeInForce"], continuation["quantity"], continuation["price"]) == ("GTX", "0.09", root["price"])
    assert journal.order(continuation["newClientOrderId"]).strategy_state["continues_root"] == "true"
    report(venue, continuation, 571, "FILLED", "0.09", [(2, "0.09")])
    venue.trades[571][0]["time"] = current + 1
    venue.position = "0.13"
    current += 1000
    assert runtime.tick(current, window) == "replacing_reduction"
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    posted = [fields for method, _, fields in requests if method == "POST"]
    assert [fields["side"] for fields in posted] == [*opening_sides, "SELL", "BUY"]
    assert posted[-2]["quantity"] == "0.13" and posted[-2]["reduceOnly"] == "true"
    assert posted[-1]["price"] == "59.099" and posted[-1]["quantity"] == "0.18"


@pytest.mark.parametrize("scenario", ["released", "still_working", "late_fill", "lost_ack"])
def test_leo_replaces_reduction_from_fresh_inventory_after_cancel(tmp_path, monkeypatch, demo, scenario):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_runtime import LeoVenueRuntime, QuoteWindow

    ccxt, venue, config, requests = demo
    venue.demo_cancel_execution = None
    path = tmp_path / "replacement.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL)
    fill_clock = 1796402701200
    now = fill_clock + 99
    orders = (
        (intent("root", "BUY", "0.13"), 801, "FILLED", "0.13", [(1, "0.13")]),
        ({**intent("take", "SELL", "0.13"), "price": "60.900"}, 802, "NEW", "0", []),
        ({**intent("add", "BUY", "0.18"), "price": "59.100"}, 803, "FILLED", "0.18", [(2, "0.18")]),
    )
    for order, broker, status, executed, fills in orders:
        journal.record_intent(order, known_order_id=broker)
        report(venue, order, broker, status, executed, fills)
        for fill in venue.trades[broker]:
            fill["time"] = fill_clock - 1000 if broker == 801 else fill_clock
        journal.reconcile(order["newClientOrderId"])
    venue.position = "0.31"
    venue.entry_price = str((D("0.13") * D(60) + D("0.18") * D("59.1")) / D("0.31"))
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: now, entries_paused=True)
    quotes = QuoteWindow()
    assert runtime.tick(now, quotes) == "awaiting_native_activation"
    assert runtime.next_activation_ms == fill_clock + 100
    assert all(method == "GET" for method, _, _ in requests)

    fetch = ccxt.binanceusdm.fetch

    def cancel_response(client, url, method="GET", headers=None, body=None):
        response = fetch(client, url, method, headers, body)
        if method != "DELETE":
            return response
        if scenario == "still_working":
            venue.responses["take"]["status"] = "NEW"
        if scenario in {"late_fill", "lost_ack"}:
            report(venue, orders[1][0], 802, "CANCELED", "0.02", [(3, "0.02")])
            venue.trades[802][0]["time"] = now
            venue.position = "0.29"
        if scenario == "lost_ack":
            raise ccxt.RequestTimeout("cancel acknowledgement lost")
        return response

    monkeypatch.setattr(ccxt.binanceusdm, "fetch", cancel_response)
    now += 1
    if scenario == "lost_ack":
        with pytest.raises(ccxt.RequestTimeout):
            runtime.tick(now, quotes)
        assert runtime.next_order_check_ms is None
        reopened = UsdMGridJournal(path, config, SYMBOL)
        runtime = LeoVenueRuntime(reopened, filters, lambda: D("200"), clock=lambda: now, entries_paused=True)
    else:
        assert runtime.tick(now, quotes) == "replacing_reduction"
        assert runtime.next_order_check_ms == (None if scenario == "still_working" else now)
    assert [method for method, _, _ in requests if method != "GET"] == ["DELETE"]
    if scenario == "still_working":
        assert not journal.order("take").released
        return

    if scenario in {"late_fill", "lost_ack"}:
        assert runtime.tick(now, quotes) == "awaiting_native_activation"
        assert runtime.next_activation_ms == now + 100
        now += 100
    with pytest.raises(ccxt.RequestTimeout, match="accepted before"):
        runtime.tick(now, quotes)
    holding = "holding_grid" if scenario == "released" else "holding_partial_reduction"
    assert runtime.tick(now, quotes) == holding
    posted, = [fields for method, _, fields in requests if method == "POST"]
    assert posted["quantity"] == ("0.31" if scenario == "released" else "0.29")
    assert posted["reduceOnly"] == "true"
    assert posted["price"] == "60.367"
    assert journal.order("take").released


@pytest.mark.parametrize("cross_during_reconciliation", [False, True])
def test_leo_run_checks_aggressive_root_on_native_deadline(monkeypatch, cross_during_reconciliation):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    import leo_runtime

    start = 1796402700600
    next_boundary = start + 299_400
    current = start
    tick_times = []
    stopped = Event()

    class SimulatedClock:
        def is_set(self):
            return stopped.is_set()

        def wait(self, seconds):
            nonlocal current
            current += round(seconds * 1000)

    async def stream(_window):
        await asyncio.Event().wait()

    def tick(now, _quotes):
        nonlocal current
        tick_times.append(now)
        if len(tick_times) == 1:
            runtime.next_order_check_ms = start + 500
            return "submitted_primary"
        if len(tick_times) == 2:
            runtime.next_order_check_ms = now
            return "canceled_buy"
        runtime.next_order_check_ms = None
        if len(tick_times) == 3:
            if cross_during_reconciliation:
                current = next_boundary + 50
            return "awaiting_native_boundary"
        stopped.set()
        return "submitted_primary"

    runtime = SimpleNamespace(tick=tick, next_order_check_ms=None)
    monkeypatch.setattr(leo_runtime, "stream_quotes", stream)
    monkeypatch.setattr(leo_runtime, "clock_ms", lambda: current)
    asyncio.run(leo_runtime.run(runtime, poll_seconds=1, stopped=SimulatedClock()))
    assert tick_times == [start, start + 500, start + 500, next_boundary + (50 if cross_during_reconciliation else 0)]


@pytest.mark.parametrize(
    ("side", "through_price", "outside_price", "buyer_maker"),
    [("BUY", "58.336", "58.338", True), ("SELL", "58.338", "58.336", False)],
)
def test_market_touch_then_trade_through_each_wake_owned_order_recovery(
    monkeypatch, side, through_price, outside_price, buyer_maker,
):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    import leo_runtime

    now = 1796513350548
    stopped = Event()
    tick_started, first_recovery, through_recovery = Event(), Event(), Event()
    ticks = []
    first_watch = ("owned-order", side, D("58.337"), D(0), now - 20, 569)

    def tick(_now, _quotes):
        ticks.append("signed_recovery")
        if len(ticks) == 1:
            tick_started.set()
        elif len(ticks) == 2:
            first_recovery.set()
        elif len(ticks) == 3:
            through_recovery.set()
        elif len(ticks) == 4:
            stopped.set()
        return "holding_grid"

    runtime = SimpleNamespace(
        tick=tick, prepare_flat_entry=lambda _: False, fill_watch=(first_watch,), next_order_check_ms=None,
    )

    async def stream(window):
        assert await asyncio.to_thread(tick_started.wait, 1)
        def print_trade(index, price, buyer_maker, *, market=True, clock=None):
            clock = now + index if clock is None else clock
            fields = {"e": "trade", "s": SYMBOL, "t": index, "T": clock, "E": clock, "p": price,
                      "X": "MARKET" if market else "OTHER"}
            if buyer_maker is not None:
                fields["m"] = buyer_maker
            window.add_trade(leo_runtime.PublicTrade.parse(fields, now + index))

        print_trade(1, "58.337", buyer_maker, clock=now - 21)
        print_trade(2, outside_price, buyer_maker)
        print_trade(3, "58.337", not buyer_maker)
        print_trade(4, "58.337", None)
        print_trade(5, "58.337", buyer_maker, market=False)
        assert not await asyncio.to_thread(first_recovery.wait, 0.03)
        print_trade(6, "58.337", buyer_maker)
        assert await asyncio.to_thread(first_recovery.wait, 1)
        print_trade(7, "58.337", buyer_maker)
        assert not await asyncio.to_thread(through_recovery.wait, 0.03)
        print_trade(8, through_price, buyer_maker)
        assert await asyncio.to_thread(through_recovery.wait, 1)
        print_trade(9, through_price, buyer_maker)
        assert not await asyncio.to_thread(stopped.wait, 0.03)
        runtime.fill_watch = ((first_watch[0], side, D("58.337"), D("0.20"), now - 20, 569),)
        print_trade(10, through_price, buyer_maker)

    monkeypatch.setattr(leo_runtime, "stream_quotes", stream)
    monkeypatch.setattr(leo_runtime, "clock_ms", lambda: now)

    async def verify():
        await asyncio.wait_for(
            leo_runtime.run(runtime, poll_seconds=10, stopped=stopped, prepare_mainnet_roots=True),
            timeout=2,
        )

    asyncio.run(verify())
    assert ticks == ["signed_recovery"] * 4


def test_leo_discards_invalid_trade_without_reconnecting_or_bridging_a_close(monkeypatch):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    import leo_runtime

    boundary = 1796507100000
    seen = []
    window = leo_runtime.QuoteWindow(on_trade=lambda trade: seen.append(trade.trade_id))

    def message(identifier, time):
        return {"e": "trade", "s": SYMBOL, "t": identifier, "T": time, "E": time,
                "p": "58.337", "X": "MARKET", "m": True}

    frames = iter((message(1, boundary - 1), message(2, boundary - 4000),
                   message(2, boundary + 1), message(3, boundary + 2)))
    connections = []

    class Socket:
        async def __aenter__(self):
            connections.append(True)
            return self

        async def __aexit__(self, *_):
            pass

        async def recv(self):
            frame = next(frames, None)
            if frame is None:
                raise asyncio.CancelledError
            return json.dumps(frame)

    monkeypatch.setattr(leo_runtime, "connect", lambda *_args, **_kwargs: Socket())
    monkeypatch.setattr(leo_runtime, "clock_ms", lambda: boundary + 3)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(leo_runtime._read_market_stream(
            leo_runtime.TRADE_URL, "individual trades", leo_runtime.PublicTrade.parse,
            window.add_trade, window.reset_trade_continuity, skip_invalid_frame=True,
        ))
    assert connections == [True]
    assert seen == [1, 2, 3]
    assert window.trade_minute is None


@pytest.mark.parametrize("in_flight", [False, True])
def test_leo_private_stream_wakes_only_for_its_own_new_execution(monkeypatch, in_flight):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    import leo_runtime

    now = 1796513350548
    last_probe = Event()
    ticks = asyncio.Queue()
    loop = None
    watch = ("owned-order", "BUY", D("58.337"), D("0.20"), now - 20, None if in_flight else 569)

    def tick(_now, _quotes):
        loop.call_soon_threadsafe(ticks.put_nowait, "signed recovery")
        return "holding_grid"

    runtime = SimpleNamespace(
        tick=tick, fill_watch=() if in_flight else (watch,), next_order_check_ms=None,
        submitting_fill_watch=watch if in_flight else None,
    )

    async def public(_window):
        await asyncio.Event().wait()

    async def private(observe, reconnect):
        assert await asyncio.wait_for(ticks.get(), 1) == "signed recovery"
        base = {"s": SYMBOL, "ps": "BOTH", "x": "TRADE", "X": "PARTIALLY_FILLED",
                "S": "BUY", "i": 569, "c": "owned-order", "z": "0.30"}

        def send(changes=None, *, clock=now):
            observe({"e": "ORDER_TRADE_UPDATE", "T": clock, "o": {**base, **(changes or {})}})

        for invalid in (
            {"s": "BTCUSDT"}, {"c": "other-order"}, {"S": "SELL"}, {"x": "NEW"},
            {"ps": "LONG"}, {"z": "NaN"}, {"z": "0.20"}, {"i": None},
            {"i": 570} if not in_flight else {"x": "CANCELED"},
        ):
            send(invalid)
        send(clock=now - 21)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(ticks.get(), 0.03)

        send()
        assert await asyncio.wait_for(ticks.get(), 1) == "signed recovery"
        send()
        send({"z": "0.25"})
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(ticks.get(), 0.03)

        send({"z": "0.40", "X": "FILLED"})
        assert await asyncio.wait_for(ticks.get(), 1) == "signed recovery"
        reconnect()
        assert await asyncio.wait_for(ticks.get(), 1) == "signed recovery"
        last_probe.set()

    monkeypatch.setattr(leo_runtime, "stream_quotes", public)
    monkeypatch.setattr(leo_runtime, "clock_ms", lambda: now)

    async def verify():
        nonlocal loop
        loop = asyncio.get_running_loop()
        worker = asyncio.create_task(leo_runtime.run(runtime, 10, account_stream=private))
        try:
            assert await asyncio.to_thread(last_probe.wait, 4)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    asyncio.run(verify())


def test_leo_private_stream_renews_and_resubscribes_without_revoking_the_wallet_key(monkeypatch):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    import leo_runtime

    opened = []
    actions = []
    observed = []
    links = []

    class Exchange:
        def fapiprivate_post_listenkey(self):
            actions.append("start")
            return {"listenKey": f"fixture-key-{len(opened) + 1}"}

        def fapiprivate_put_listenkey(self):
            actions.append("renew")

    class Socket:
        async def __aenter__(self):
            opened.append(self)
            return self

        async def __aexit__(self, *_args):
            pass

        async def recv(self):
            if len(opened) == 1:
                if "renew" not in actions:
                    await asyncio.Event().wait()
                return json.dumps({"data": {"e": "listenKeyExpired"}})
            if not observed:
                return json.dumps({"stream": "fixture-key-2", "data": {"e": "ORDER_TRADE_UPDATE"}})
            await asyncio.Event().wait()

    def connect(url, **kwargs):
        parsed = urlsplit(url)
        links.append((parsed.scheme, parsed.netloc, parsed.path, dict(parse_qsl(parsed.query))))
        return Socket()

    monkeypatch.setattr(sdk, "_usdm_order_exchange", lambda _: Exchange())
    monkeypatch.setattr(leo_runtime, "connect", connect)
    monkeypatch.setattr(leo_runtime, "ACCOUNT_STREAM_RENEW_SECONDS", 0.015)

    async def verify():
        arrived = asyncio.Event()
        connections = []

        def observe(event):
            observed.append(event)
            arrived.set()

        worker = asyncio.create_task(leo_runtime.stream_account_orders(
            SimpleNamespace(is_testnet=False), observe, lambda: connections.append("reconcile"),
        ))
        try:
            await asyncio.wait_for(arrived.wait(), 2)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        assert connections == ["reconcile", "reconcile"]

    asyncio.run(verify())
    assert actions == ["start", "renew", "start"]
    assert observed == [{"e": "ORDER_TRADE_UPDATE"}]
    assert links == [
        ("wss", "fstream.binance.com", "/private/ws",
         {"listenKey": f"fixture-key-{number}", "events": "ORDER_TRADE_UPDATE"})
        for number in (1, 2)
    ]


def test_leo_signed_poll_recovers_a_fill_while_the_account_stream_is_disconnected(tmp_path, monkeypatch, demo):
    research = Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"
    monkeypatch.syspath_prepend(str(research))
    import leo_runtime

    _, venue, config, requests = demo
    journal = UsdMGridJournal(tmp_path / "account-stream.sqlite3", config, SYMBOL)
    boundary = 1796402700000
    now = boundary + 600
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = leo_runtime.LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: now)
    quotes = leo_runtime.QuoteWindow()
    quotes.add_minute(leo_runtime.ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    quotes.add(leo_runtime.BookQuote(now - 1, 1, D("60.000"), D("60.001")))

    def return_new_order(fields):
        order_id = 569 if fields["side"] == "BUY" else 570
        report(venue, fields, order_id, "NEW", "0")
        return {"orderId": order_id}

    venue.new_order_receipt = return_new_order
    assert runtime.tick(now, quotes) == "submitted_primary"
    root, = [fields for method, _, fields in requests if method == "POST"]
    waiting, reduced = Event(), Event()
    original_tick = runtime.tick

    def tick(at, window):
        result = original_tick(at, window)
        if result == "holding_entry":
            waiting.set()
        if result == "submitted_resting_reduction":
            reduced.set()
        return result

    async def disconnected(*_callbacks):
        nonlocal now
        assert await asyncio.to_thread(waiting.wait, 1)
        report(venue, root, 569, "FILLED", root["quantity"], [(1, root["quantity"])])
        venue.trades[569][0]["time"] = now + 1
        venue.position, venue.entry_price = root["quantity"], root["price"]
        now += 150
        await asyncio.Event().wait()

    monkeypatch.setattr(runtime, "tick", tick)
    monkeypatch.setattr(leo_runtime, "stream_quotes", disconnected)
    monkeypatch.setattr(leo_runtime, "clock_ms", lambda: now)

    async def verify():
        async def no_account_events(*_callbacks):
            await asyncio.Event().wait()

        worker = asyncio.create_task(leo_runtime.run(runtime, 0.03, account_stream=no_account_events))
        try:
            assert await asyncio.to_thread(reduced.wait, 1)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    asyncio.run(verify())
    _, reduction = [fields for method, _, fields in requests if method == "POST"]
    assert (reduction["side"], reduction["reduceOnly"], reduction["quantity"]) == (
        "SELL", "true", root["quantity"],
    )
    assert journal.order(root["newClientOrderId"]).executed == D(root["quantity"])


@pytest.mark.parametrize("can_prepare", [True, False])
def test_leo_idle_worker_schedules_preparation_and_the_decision(monkeypatch, can_prepare):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    import leo_runtime

    gate = 1796507100600
    now = gate - 3000
    attempted = []
    ticks = []
    done = Event()

    class SimulatedClock:
        is_set = done.is_set

        def wait(self, seconds):
            nonlocal now
            now += round(seconds * 1000)
            return done.is_set()

    async def feed(_window):
        await asyncio.Future()

    def prepare(decision):
        assert decision == gate
        attempted.append(now)
        return can_prepare and len(attempted) == 2

    def tick(when, _snapshot):
        ticks.append(when)
        if when == gate:
            done.set()
            return "submitted_primary"
        return "holding_grid" if can_prepare and when == gate - 2000 else "awaiting_native_boundary"

    runtime = SimpleNamespace(tick=tick, prepare_flat_entry=prepare, next_order_check_ms=None)
    monkeypatch.setattr(leo_runtime, "stream_quotes", feed)
    monkeypatch.setattr(leo_runtime, "clock_ms", lambda: now)
    asyncio.run(leo_runtime.run(runtime, 1, SimulatedClock(), prepare_mainnet_roots=True))
    assert attempted == ([gate - 2000, gate - 1000] if can_prepare else [gate - 2000])
    assert ticks == [gate - 3000, gate - 2000, gate]


@pytest.mark.parametrize("scenario", ["late_reconcile", "restart_after_expiry", "abandoned"])
def test_leo_falls_back_only_after_confirmed_unsent_expiry(tmp_path, monkeypatch, demo, scenario):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_binance_order_preflight import leo_client_order_id
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow

    ccxt, _, config, requests = demo
    path = tmp_path / "runtime.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL)
    boundary = 1796402700000
    decision = boundary + 600
    deadline = boundary + 1100
    original_id = leo_client_order_id(f"live:{boundary}:root", 0)
    current = deadline if scenario == "late_reconcile" else decision
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current)
    window = QuoteWindow()
    window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    window.add(BookQuote(boundary - 1, 1, D("60.000"), D("60.001")))
    window.add(BookQuote(decision - 1, 2, D("59.996"), D("59.997")))

    if scenario == "late_reconcile":
        assert runtime.tick(decision, window) == "expired_unsent"
    else:
        with monkeypatch.context() as interrupted:
            def stop_before_network(_client):
                raise RuntimeError("stopped after durable staging")

            interrupted.setattr(journal, "submit_limit", stop_before_network)
            with pytest.raises(RuntimeError, match="durable staging"):
                runtime.tick(decision, window)
        if scenario == "abandoned":
            journal.abandon_unsent(original_id)

    current = deadline
    journal = UsdMGridJournal(path, config, SYMBOL)
    runtime = LeoVenueRuntime(journal, filters, lambda: D("999"), clock=lambda: current)
    if scenario == "restart_after_expiry":
        assert runtime.tick(current, QuoteWindow()) == "expired_unsent"
    assert not any(method == "POST" for method, _, _ in requests)
    original = journal.order(original_id)
    assert original.released and original.broker_order_id is None
    if scenario == "abandoned":
        assert runtime.tick(current, QuoteWindow()) == "root_already_handled"
        assert not any(method == "POST" for method, _, _ in requests)
        return
    assert runtime.next_order_check_ms == current or scenario == "late_reconcile"
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, QuoteWindow())
    fallback, = [fields for method, _, fields in requests if method == "POST"]
    assert (fallback["price"], fallback["quantity"], fallback["timeInForce"]) == ("59.999", "0.13", "GTX")
    assert fallback["newClientOrderId"] == leo_client_order_id(original_id + ":fallback", 0)


@pytest.mark.parametrize("branch", ["initial_passive", "active_fallback", "expiry"])
def test_leo_retries_rejected_root_only_with_fresh_maker_quote(tmp_path, monkeypatch, demo, branch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "research/binance_quant_leaders_20261202_v1"))
    from leo_binance_order_preflight import leo_client_order_id
    from leo_runtime import BookQuote, ClosedMinute, LeoVenueRuntime, QuoteWindow
    from src.trading.connectors.binance import usdm_grid_journal

    ccxt, venue, config, requests = demo
    venue.demo_cancel_execution = None
    path = tmp_path / "runtime.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL)
    boundary = 1796402700000
    current = boundary + 600
    monkeypatch.setattr(usdm_grid_journal, "time_ns", lambda: current * 1_000_000)
    filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "1000"},
               "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
               "MIN_NOTIONAL": {"notional": "5"}}
    runtime = LeoVenueRuntime(journal, filters, lambda: D("200"), clock=lambda: current)
    window = QuoteWindow()
    window.add_minute(ClosedMinute(boundary, boundary + 1, boundary + 80, D("60.000")))
    window.add(BookQuote(boundary - 1, 1, D("60.000"), D("60.001")))
    if branch == "active_fallback":
        window.add(BookQuote(current - 1, 2, D("59.996"), D("59.997")))
        with pytest.raises(ccxt.RequestTimeout):
            runtime.tick(current, window)
        current = boundary + 1100
        assert runtime.tick(current, window) == "canceled_buy"
    venue.new_order_error = -5022
    assert runtime.tick(current, window) == "post_only_rejected"
    published = [fields for method, _, fields in requests if method == "POST"]
    failed = published[-1]
    failed_id = failed["newClientOrderId"]
    original = journal.order(failed_id)
    expiry = int(original.strategy_state["runtime_expiry_ms"])
    assert original.strategy_state["rejection_observed_ms"] == str(current)
    assert (failed["price"], failed["quantity"], failed["timeInForce"]) == ("59.999", "0.13", "GTX")

    reopened = UsdMGridJournal(path, config, SYMBOL)
    runtime = LeoVenueRuntime(reopened, filters, lambda: D("999"), clock=lambda: current)
    assert runtime.tick(current, window) == "awaiting_passive_root_book"
    current += 1
    window.add(BookQuote(current, 3, D("59.998"), D("59.999")))
    assert runtime.tick(current, window) == "awaiting_passive_root_book"
    current += 1
    window.add(BookQuote(current, 4, D("60.003"), D("60.004")))
    assert sum(method == "POST" for method, _, _ in requests) == len(published)
    if branch == "expiry":
        tick_started = current
        current = expiry
        assert runtime.tick(tick_started, window) == "awaiting_native_boundary"
        assert sum(method == "POST" for method, _, _ in requests) == len(published)
        return
    venue.new_order_error = None
    with pytest.raises(ccxt.RequestTimeout):
        runtime.tick(current, window)
    successful = [fields for method, _, fields in requests if method == "POST"][-1]
    successor = successful["newClientOrderId"]
    assert successor == leo_client_order_id(failed_id + ":passive-retry", 0)
    assert successful == {**failed, "newClientOrderId": successor}
    assert int(reopened.order(successor).strategy_state["runtime_expiry_ms"]) == expiry
    assert runtime.tick(current + 1, window) == "holding_entry"
    assert sum(method == "POST" for method, _, _ in requests) == len(published) + 1


def test_demo_signed_transport_recovers_lost_ack_partial_fill_and_cancel(tmp_path, demo):
    ccxt, venue, config, requests = demo
    path = tmp_path / "demo.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL)
    root = {**intent("leo-root", "BUY", "0.55"), "timeInForce": "GTC"}
    journal.record_intent(root, strategy_state={"phase": "aggressive_root"})
    with pytest.raises(ccxt.RequestTimeout):
        journal.submit_demo_limit("leo-root")
    assert journal.order("leo-root").status == "SUBMITTING"
    with pytest.raises(UsdMObservationError, match="unresolved"):
        journal.startup()
    with pytest.raises(UsdMObservationError, match="reserved"):
        journal.record_intent({**root, "newClientOrderId": "premature-retry"})

    restarted = UsdMGridJournal(path, config, SYMBOL)
    report(venue, root, 569, "PARTIALLY_FILLED", "0.18", [(99111, "0.18")])
    venue.position = "0.18"
    (restored,) = restarted.recover_pending_orders()
    assert restored.broker_order_id == 569 and restored.executed == Decimal("0.18")
    assert restored.strategy_state == {"phase": "aggressive_root"}
    assert restarted.submit_demo_limit("leo-root") == restored
    assert restarted.startup().quantity == Decimal("0.18")
    assert sum(method == "POST" for method, _, _ in requests) == 1

    with pytest.raises(UsdMObservationError, match="do not cover"):
        restarted.cancel_demo_limit("leo-root", requested_at_ms=1700000001000)
    tracked = restarted.order("leo-root")
    assert tracked == replace(restored, cancel_requested_at_ms=1700000001000)
    with pytest.raises(UsdMObservationError, match="reserved"):
        restarted.record_intent({**root, "newClientOrderId": "premature-fallback"})
    report(venue, root, 569, "CANCELED", "0.52", [(99111, "0.18"), (99115, "0.34")])
    venue.position = "0.52"
    final = restarted.cancel_demo_limit("leo-root")
    assert final.released and final.executed == Decimal("0.52")
    assert final.cancel_requested_at_ms == 1700000001000
    assert restarted.startup().open_client_order_ids == ()
    assert sum(method == "DELETE" for method, _, _ in requests) == 1
    restarted.record_intent({**root, "newClientOrderId": "leo-fallback", "quantity": "0.03"})


def test_grid_and_incumbent_contend_for_one_wallet_without_retrying_lost_ack(tmp_path, demo):
    ccxt, _, config, requests = demo
    wallet = tmp_path / "margin.sqlite3"
    scope = margin_account_scope("demo", "demo-shared-venue-alias")
    incumbent = UsdMSharedMarginReservations(wallet, scope, "demo")
    reservations = UsdMSharedMarginReservations(wallet, scope, "demo")
    admission = GridMarginAdmission(reservations, lambda _: D("60"))
    path = tmp_path / "leo.sqlite3"
    journal = UsdMGridJournal(path, config, SYMBOL, margin_admission=admission)
    root = {**intent("leo-root", "BUY", "0.55"), "timeInForce": "GTX"}
    journal.record_intent(root)

    assert incumbent.reserve("nfi-btc", "incumbent", "BTCUSDT", D("60"), lambda: D("100"))
    with pytest.raises(UsdMObservationError, match="insufficient unreserved"):
        journal.submit_demo_limit("leo-root")
    assert journal.order("leo-root").status == "UNKNOWN"
    assert not any(method == "POST" for method, _, _ in requests)

    incumbent.reconcile("incumbent", UsdMMarginReconciliation(scope, "demo", "nfi-btc", "BTCUSDT", "terminal_without_exposure"))
    with pytest.raises(ccxt.RequestTimeout):
        journal.submit_demo_limit("leo-root")
    with pytest.raises(UsdMObservationError, match="requires its shared margin admission"):
        UsdMGridJournal(path, config, SYMBOL)
    other = UsdMSharedMarginReservations(tmp_path / "wrong.sqlite3", scope, "demo")
    with pytest.raises(UsdMObservationError, match="enrolled in a different shared margin ledger"):
        UsdMGridJournal(path, config, SYMBOL, margin_admission=replace(admission, reservations=other))
    restarted = UsdMGridJournal(path, config, SYMBOL, margin_admission=admission)
    assert restarted.submit_demo_limit("leo-root").status == "NEW"
    assert sum(method == "POST" for method, _, _ in requests) == 1
    with pytest.raises(UsdMObservationError, match="insufficient unreserved"):
        incumbent.reserve("nfi-eth", "incumbent", "ETHUSDT", D("41"), lambda: D("100"))
    with pytest.raises(UsdMObservationError, match="different wallet"):
        reservations.reconcile("leo", UsdMMarginReconciliation("other", "demo", "leo-root", SYMBOL, "margin_visible_in_wallet"))
    with pytest.raises(UsdMObservationError, match="has not reconciled"):
        reservations.reconcile("leo", UsdMMarginReconciliation(scope, "demo", "leo-root", SYMBOL, "received_ack"))

    reservations.reconcile("leo", UsdMMarginReconciliation(scope, "demo", "leo-root", SYMBOL, "margin_visible_in_wallet"))
    with pytest.raises(UsdMObservationError, match="insufficient unreserved"):
        incumbent.reserve("nfi-eth", "incumbent", "ETHUSDT", D("41"), lambda: D("40"))
    assert incumbent.reserve("nfi-eth", "incumbent", "ETHUSDT", D("40"), lambda: D("40"))


def test_simultaneous_margin_claims_only_admit_one_participant(tmp_path):
    wallet = tmp_path / "margin.sqlite3"
    ready = Barrier(2, timeout=5)

    def claim(owner, symbol):
        journal = UsdMSharedMarginReservations(wallet, "shared", "demo")
        ready.wait()
        try:
            return journal.reserve(owner, owner, symbol, D("60"), lambda: D("100"))
        except UsdMObservationError as error:
            assert "insufficient unreserved" in str(error)
            return False

    with ThreadPoolExecutor(max_workers=2) as workers:
        leo = workers.submit(claim, "leo", SYMBOL)
        incumbent = workers.submit(claim, "incumbent", "ETHUSDT")
        assert int(leo.result()) + int(incumbent.result()) == 1

    reopened = UsdMSharedMarginReservations(wallet, "shared", "demo")
    assert reopened.pending_margin() == D("60")
    with pytest.raises(UsdMObservationError, match="does not own"):
        reopened.reserve("wrong-hype-owner", "incumbent", SYMBOL, D("1"), lambda: D("100"))
    with pytest.raises(UsdMObservationError, match="different account"):
        UsdMSharedMarginReservations(wallet, "other", "demo")


def test_terminal_grid_partial_fill_releases_shared_margin_only_after_wallet_catches_up(tmp_path, demo):
    ccxt, venue, config, requests = demo
    path = tmp_path / "grid.sqlite3"
    scope = margin_account_scope("demo", "demo-shared-venue-alias")
    ledger = UsdMSharedMarginReservations(tmp_path / "margin.sqlite3", scope, "demo")
    admission = GridMarginAdmission(ledger, lambda _: D("60"))
    journal = UsdMGridJournal(path, config, SYMBOL, margin_admission=admission)
    root = {**intent("leo-root", "BUY", "0.55"), "timeInForce": "GTX"}
    journal.record_intent(root)
    with pytest.raises(ccxt.RequestTimeout):
        journal.submit_demo_limit("leo-root")
    report(venue, root, 569, "CANCELED", "0.52", [(99111, "0.52")])

    final = journal.reconcile("leo-root")
    assert final.released and final.executed == D("0.52")
    assert ledger.pending_client_id("leo", SYMBOL) == "leo-root"
    restarted = UsdMGridJournal(path, config, SYMBOL, margin_admission=admission)
    restarted.record_intent({**root, "newClientOrderId": "leo-next"})
    venue.wallet_position = "0.52"
    venue.wallet_clock -= 1
    with pytest.raises(UsdMObservationError, match="awaiting wallet reconciliation"):
        restarted.submit_demo_limit("leo-next")
    assert sum(method == "POST" for method, _, _ in requests) == 1

    venue.wallet_clock += 1
    venue.available = "65"
    restarted.recover_pending_orders()
    assert ledger.pending_client_id("leo", SYMBOL) is None
    with pytest.raises(UsdMObservationError, match="insufficient unreserved"):
        ledger.reserve("nf-oversized", "incumbent", "BTCUSDT", D("66"), lambda: D(venue.available))
    with pytest.raises(ccxt.RequestTimeout):
        restarted.submit_demo_limit("leo-next")
    assert ledger.pending_client_id("leo", SYMBOL) == "leo-next"
    assert sum(method == "POST" for method, _, _ in requests) == 2


def test_demo_identity_cannot_open_live_journal_or_write_with_readonly_config(tmp_path, demo):
    _, _, config, requests = demo
    path = tmp_path / "live.sqlite3"
    live = replace(config, profile="live-readonly", readonly=True)
    original = UsdMGridJournal(path, live, SYMBOL)
    assert live.host == sdk.USDM_LIVE_HOST
    assert config.host == sdk.USDM_DEMO_HOST
    with pytest.raises(UsdMObservationError, match="API identity"):
        UsdMGridJournal(path, config, SYMBOL)
    with pytest.raises(sdk.BinanceConfigError, match="write-enabled demo"):
        original.submit_demo_limit("unused")
    readonly = UsdMGridJournal(tmp_path / "demo.sqlite3", replace(config, readonly=True), SYMBOL)
    assert readonly.startup().quantity == 0
    with pytest.raises(sdk.BinanceConfigError, match="write-enabled demo"):
        readonly.cancel_demo_limit("unused")
    assert requests and {method for method, _, _ in requests} == {"GET"}


def test_demo_rejects_a_mixed_environment_before_a_signed_request(monkeypatch, demo):
    ccxt, _, config, requests = demo
    configure_demo = ccxt.binanceusdm.enable_demo_trading

    def wrong_host(client, enabled):
        configure_demo(client, enabled)
        client.urls["api"]["fapiPrivate"] = "https://fapi.binance.com/fapi/v1"

    monkeypatch.setattr(ccxt.binanceusdm, "enable_demo_trading", wrong_host)
    with pytest.raises(UsdMObservationError, match="unapproved host"):
        sdk.usdm_demo_order_exchange(config)
    assert not requests


def test_demo_and_live_config_switches_require_environment_credentials(monkeypatch, demo):
    _, _, config, _ = demo
    live = replace(config, profile="live-readonly", readonly=True)
    monkeypatch.setattr(sdk, "load_config", lambda: live)
    assert sdk.build_config({"profile": "paper"}).api_key == ""
    explicit = {"api_key": "explicit-demo-key", "api_secret": "explicit-demo-secret"}
    actual = sdk.build_config({"profile": "paper"}, overrides=explicit)
    assert (actual.api_key, actual.api_secret) == tuple(explicit.values())
    monkeypatch.setattr(sdk, "load_config", lambda: config)
    live_config = sdk.build_config({"profile": "live-readonly"})
    assert live_config.api_secret == "" and live_config.readonly is True
    assert sdk.build_config().api_key == config.api_key


def test_concurrent_demo_submission_claims_the_client_id_once(tmp_path, monkeypatch, demo):
    ccxt, _, config, requests = demo
    fetch = ccxt.binanceusdm.fetch
    started, release = Event(), Event()

    def pause_delivery(client, url, method="GET", headers=None, body=None):
        if method == "POST":
            started.set()
            assert release.wait(5)
        return fetch(client, url, method, headers, body)

    monkeypatch.setattr(ccxt.binanceusdm, "fetch", pause_delivery)
    path = tmp_path / "shared.sqlite3"
    first, second = [UsdMGridJournal(path, config, SYMBOL) for _ in range(2)]
    first.record_intent({**intent("leo-root", "BUY"), "timeInForce": "GTC"})
    with ThreadPoolExecutor() as executor:
        submission = executor.submit(first.submit_demo_limit, "leo-root")
        try:
            assert started.wait(5)
            assert second.submit_demo_limit("leo-root").status == "SUBMITTING"
        finally:
            release.set()
        with pytest.raises(ccxt.RequestTimeout):
            submission.result(timeout=5)
    assert sum(method == "POST" for method, _, _ in requests) == 1
