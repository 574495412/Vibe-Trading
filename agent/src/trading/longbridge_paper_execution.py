"""Bounded, journaled broker-paper execution. Never accepts live credentials.

The user explicitly authorized the paper broker's cross-currency buying power.
Only owned orders/positions may be managed. Each intent is durable before the
network call; a missing acknowledgment blocks retries pending reconciliation.
"""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_UP
import json
from pathlib import Path
import uuid

from .longbridge_paper_runtime import paper_config, private_values, save, stamp, SYMBOLS

D = Decimal
TERMINAL = {"Filled", "Canceled", "Rejected", "Expired", "PartialWithdrawal"}


class PaperExecution:
    symbols = SYMBOLS
    currency = 'USD'
    capital_limit = D(10000)
    board_lots = None

    def __init__(self, credentials, root, *, hk_board_lots=None):
        from longbridge import openapi
        self.api = openapi
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if hk_board_lots is not None:
            if not hk_board_lots or any(not s.endswith('.HK') or int(n) != n or n < 1 for s, n in hk_board_lots.items()):
                raise ValueError('invalid_hk_board_lots')
            self.symbols = tuple(hk_board_lots)
            self.board_lots = hk_board_lots
            self.currency = 'HKD'
            self.capital_limit = D(100000)
        values = private_values(credentials, ("LONGBRIDGE_APP_KEY", "LONGBRIDGE_APP_SECRET", "LONGBRIDGE_ACCESS_TOKEN"))
        cfg = paper_config(openapi, values)
        self.trade = openapi.TradeContext(cfg)
        # This authenticated read must succeed under the server-enforced guard.
        self.trade.account_balance(currency=self.currency)
        self.quote = openapi.QuoteContext(cfg)

    def positions(self):
        return {p.symbol: {"quantity": str(p.quantity), "available_quantity": str(p.available_quantity)}
                for ch in self.trade.stock_positions().channels for p in ch.positions}

    def detail(self, order_id):
        o = self.trade.order_detail(order_id)
        charge = o.charge_detail
        return {"order_id": o.order_id, "symbol": o.symbol, "side": str(o.side),
                "status": str(o.status), "quantity": str(o.quantity), "price": str(o.price),
                "executed_quantity": str(o.executed_quantity), "executed_price": str(o.executed_price),
                "charge_total": str(charge.total_amount), "charge_currency": charge.currency,
                "fees": [{"code": fee.code, "amount": str(fee.amount), "currency": fee.currency}
                         for item in charge.items for fee in item.fees],
                "updated_at": str(o.updated_at), "remark": o.remark}

    def reconcile(self, name):
        path = self.root / (name + ".json")
        entry = json.loads(path.read_text())
        if not entry.get("order_id"):
            # Recover an accepted request after a timeout/crash from its durable remark.
            candidates = self.trade.history_orders(start_at=datetime.fromisoformat(entry["created_at_utc"]),
                                                   end_at=datetime.now(timezone.utc))
            candidates += self.trade.today_orders()
            matches = {o.order_id: o for o in candidates if o.remark == entry["remark"]}
            if len(matches) != 1:
                raise RuntimeError("AMBIGUOUS_SUBMISSION_REQUIRES_RECONCILIATION")
            entry["order_id"] = next(iter(matches))
        entry["detail"] = self.detail(entry["order_id"])
        executions = self.trade.history_executions(symbol=entry["symbol"],
                          start_at=datetime.fromisoformat(entry["created_at_utc"]), end_at=datetime.now(timezone.utc))
        executions += self.trade.today_executions(order_id=entry["order_id"])
        unique_executions = {e.trade_id: e for e in executions if e.order_id == entry["order_id"]}
        new_fills = [{"trade_id": e.trade_id, "order_id": e.order_id, "symbol": e.symbol,
                           "quantity": str(e.quantity), "price": str(e.price), "trade_done_at": str(e.trade_done_at)}
                          for e in unique_executions.values()]
        retained = {e["trade_id"]: e for e in entry.get("fills", [])}
        retained.update({e["trade_id"]: e for e in new_fills})
        entry["fills"] = list(retained.values())
        entry["reconciled_at_utc"] = stamp()
        save(path, entry)
        return entry

    def submit(self, name, symbol, side, quantity, budget, *, owned_quantity=0, diagnostic=False, limit_price=None, execution_session=None):
        if symbol not in self.symbols or side not in {"Buy", "Sell"}:
            raise ValueError("unsupported_order")
        quantity, budget = D(str(quantity)), D(str(budget))
        if quantity <= 0 or quantity != quantity.to_integral_value() or not 0 < budget <= self.capital_limit:
            raise ValueError("invalid_quantity_or_budget")
        if self.board_lots and quantity % self.board_lots[symbol] != 0:
            raise ValueError('not_a_hk_board_lot')
        if diagnostic and (symbol != "QUAL.US" or quantity != 1):
            raise ValueError("diagnostic_is_exactly_one_QUAL_share")
        path = self.root / (name + ".json")
        if path.exists():
            return self.reconcile(name)
        book = self.quote.depth(symbol)
        best = book.asks[0].price if side == "Buy" else book.bids[0].price
        if best is None or best <= 0:
            raise ValueError("no_executable_book")
        price = D(str(limit_price)) if limit_price is not None else (best + D(".01") if side == "Buy" else best - D(".01"))
        if self.currency == 'USD':
            price = price.quantize(D(".01"), rounding=ROUND_UP if side == "Buy" else ROUND_DOWN)
        reserve = D(30) if self.currency == 'HKD' else D(10)
        if price <= 0 or quantity * price + max(reserve, quantity * price * D(".006")) > budget:
            raise ValueError("order_exceeds_budget_including_fee_reserve")
        if side == "Buy":
            buying_power = self.trade.estimate_max_purchase_quantity(symbol=symbol, order_type=self.api.OrderType.LO,
                           side=self.api.OrderSide.Buy, price=price, currency=self.currency)
            limit = buying_power.cash_max_qty if self.currency == 'HKD' else buying_power.margin_max_qty
            if quantity > limit:
                raise ValueError("broker_buying_power_insufficient")
            if self.currency == 'HKD':
                balances = self.trade.account_balance(currency='HKD')
                available = sum(D(i.available_cash) for a in balances for i in a.cash_infos if i.currency == 'HKD')
                if quantity * price + max(reserve, quantity * price * D('.006')) > available:
                    raise ValueError('hk_cash_insufficient_no_borrowing')
        else:
            p = self.positions().get(symbol, {"available_quantity": "0"})
            if quantity > min(D(p["available_quantity"]), D(str(owned_quantity))):
                raise ValueError("cannot_sell_unowned_or_unavailable_shares")
        request_id = str(uuid.uuid4())
        entry = {"created_at_utc": stamp(), "symbol": symbol, "side": side, "quantity": str(quantity),
                 "price": str(price), "budget_usd" if self.currency == 'USD' else "budget_hkd": str(budget), "request_id": request_id,
                 "remark": "vibe-paper-" + request_id[:18], "paper_server_guard": True,
                 "diagnostic": diagnostic, "currency": self.currency,
                 "cross_currency_paper_buying_power_authorized": self.currency == 'USD',
                 "execution_session": execution_session,
                 "state": "INTENT_PERSISTED_BEFORE_SUBMIT"}
        save(path, entry)
        response = self.trade.submit_order(symbol=symbol, order_type=self.api.OrderType.LO,
                   side=getattr(self.api.OrderSide, side), submitted_quantity=quantity,
                   time_in_force=self.api.TimeInForceType.Day, submitted_price=price,
                   outside_rth=self.api.OutsideRTH.RTHOnly, remark=entry["remark"], client_request_id=request_id)
        entry.update(order_id=response.order_id, state="ACKNOWLEDGED", acknowledged_at_utc=stamp())
        save(path, entry)
        return self.reconcile(name)

    def cancel_owned(self, name):
        entry = self.reconcile(name)
        if entry["detail"]["status"].split(".")[-1] not in TERMINAL:
            self.trade.cancel_order(entry["order_id"])
        return self.reconcile(name)
