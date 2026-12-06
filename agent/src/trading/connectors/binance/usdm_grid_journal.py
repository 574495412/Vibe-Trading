"""Durable ownership and fill reconciliation for one Binance USD-M long grid."""

from collections.abc import Callable, Mapping
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import sqlite3
from time import time_ns

from src.trading.connectors.binance import sdk
from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_grid_startup import (
    UsdMGridAccountRequirements,
    UsdMGridMarginModeError,
    UsdMGridStartup,
    UsdMOwnedLimitOrder,
)
from src.trading.connectors.binance.usdm_margin_reservations import (
    UsdMEntryBudgetExceeded,
    UsdMMarginReconciliation,
    UsdMSharedMarginReservations,
    verified_available_usdt,
)
from src.trading.connectors.binance.usdm_order_recovery import (
    UsdMLimitFill,
    UsdMLimitOrderFillEvidence,
    nonnegative_decimal,
    reconcile_usdm_limit_order,
)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS grid_state (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    key_fingerprint TEXT NOT NULL,
    symbol TEXT NOT NULL,
    quantity TEXT NOT NULL,
    revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    client_id TEXT PRIMARY KEY,
    side TEXT NOT NULL,
    intent TEXT NOT NULL,
    broker_order_id INTEGER UNIQUE,
    status TEXT NOT NULL,
    released INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS pending_side ON orders(side) WHERE released = 0;
CREATE TABLE IF NOT EXISTS fills (
    client_id TEXT NOT NULL REFERENCES orders(client_id),
    trade_id INTEGER NOT NULL,
    receipt TEXT NOT NULL,
    PRIMARY KEY (client_id, trade_id)
);
"""
_ZERO = Decimal(0)
LEO_ACCOUNT_REQUIREMENTS = UsdMGridAccountRequirements(leverage=16, margin_type="CROSSED")
LEO_ROOT_PREPARATION_MS = 2_000
logger = logging.getLogger(__name__)


def _intent_payload(fields, state, cancel_requested_at_ms=None):
    if state is None and cancel_requested_at_ms is None:
        return fields
    return {"format": "intent_with_strategy_state", "intent": fields, "strategy_state": state,
            **({"cancel_requested_at_ms": cancel_requested_at_ms} if cancel_requested_at_ms is not None else {})}


@dataclass(frozen=True)
class GridOrderRecord:
    intent: Mapping[str, str]
    broker_order_id: int | None
    status: str
    released: bool
    fills: tuple[UsdMLimitFill, ...]
    strategy_state: Mapping[str, str] | None = None
    cancel_requested_at_ms: int | None = None

    @property
    def executed(self) -> Decimal:
        return sum((fill.quantity for fill in self.fills), _ZERO)

    @property
    def reserved_reduction(self) -> Decimal:
        if self.released or self.intent["side"] != "SELL":
            return _ZERO
        return Decimal(self.intent["quantity"]) - self.executed


@dataclass(frozen=True)
class GridMarginAdmission:
    reservations: UsdMSharedMarginReservations
    margin_for_intent: Callable[[Mapping[str, str]], Decimal]
    reserve_for_incumbent_usdt: Decimal = Decimal(0)
    max_position_notional_usdt: Decimal | None = None
    margin_type: str = LEO_ACCOUNT_REQUIREMENTS.margin_type
    read_incumbent_reserve: Callable[[], Decimal | None] | None = None
    taker_fee_rate: Decimal | None = None

    def incumbent_reserve(self) -> Decimal:
        if self.read_incumbent_reserve is None:
            return self.reserve_for_incumbent_usdt
        amount = self.read_incumbent_reserve()
        if not isinstance(amount, Decimal) or not amount.is_finite() or amount < 0:
            raise UsdMEntryBudgetExceeded("No verified current NFI entry and rebuy reserve")
        return max(self.reserve_for_incumbent_usdt, amount)


class _PassiveContinuationChanged(UsdMObservationError):
    pass


class _StagedEntryChanged(UsdMObservationError):
    pass


@dataclass(frozen=True)
class _PreparedLeoRoot:
    decision_ms: int
    revision: int
    requirements: UsdMGridAccountRequirements
    snapshot: sdk._UsdMGridSnapshot
    transport: object


class UsdMGridJournal:
    """Read fills from the venue and commit inventory and terminal status together."""

    def __init__(self, path: Path, config: sdk.BinanceConfig, symbol: str, *,
                 margin_admission: GridMarginAdmission | None = None,
                 enable_leo_mainnet: bool = False):
        if config.market_type != "usdm" or not config.api_key:
            raise UsdMObservationError("Grid journal requires an explicit USD-M account identity")
        sdk._validate_usdm_profile(config.profile, config.readonly)
        if not re.fullmatch(r"[A-Z0-9_]{1,30}", symbol):
            raise UsdMObservationError("Grid journal requires an exact USD-M symbol")
        if type(enable_leo_mainnet) is not bool:
            raise UsdMObservationError("Leo mainnet requires an explicit boolean opt-in")
        if enable_leo_mainnet and (config.is_testnet or margin_admission is None or symbol != "HYPEUSDT"):
            raise UsdMObservationError("Leo mainnet requires HYPEUSDT and an enrolled shared wallet")
        if margin_admission is not None:
            environment = "demo" if config.is_testnet else "mainnet"
            if (symbol != "HYPEUSDT" or margin_admission.reservations.environment != environment
                    or (not enable_leo_mainnet and environment == "mainnet")):
                raise UsdMObservationError("Shared grid margin requires the matching Leo environment")
        self._path, self._config, self.symbol = path, config, symbol
        self._margin_admission = margin_admission
        self._mainnet_enabled = enable_leo_mainnet
        self._prepared_root: _PreparedLeoRoot | None = None
        if margin_admission is not None:
            floor, cap = margin_admission.reserve_for_incumbent_usdt, margin_admission.max_position_notional_usdt
            fee = margin_admission.taker_fee_rate
            if fee is not None and (not enable_leo_mainnet or not isinstance(fee, Decimal)
                                    or not fee.is_finite() or fee < 0):
                raise UsdMObservationError("Invalid live grid reservation fee")
            if (not isinstance(floor, Decimal) or not floor.is_finite() or floor < 0
                    or (cap is not None and (not isinstance(cap, Decimal) or not cap.is_finite() or cap <= 0))):
                raise UsdMObservationError("Invalid Leo wallet risk limits")
            if (floor or cap is not None) and not enable_leo_mainnet:
                raise UsdMObservationError("Leo wallet risk limits require the enrolled mainnet adapter")
            if margin_admission.margin_type not in ("CROSSED", "ISOLATED"):
                raise UsdMObservationError("Invalid Leo margin mode")
            if margin_admission.margin_type == "ISOLATED" and (not enable_leo_mainnet or not floor or cap is None):
                raise UsdMObservationError("Shared-wallet isolated Leo requires an incumbent reserve and a notional cap")
        # The existing live read-only journals retain their original fingerprint.
        key_scope = f"{config.host}\0{config.api_key}" if config.is_testnet else config.api_key
        if enable_leo_mainnet:
            key_scope = f"{config.host}\0leo-mainnet\0{config.api_key}"
        fingerprint = sha256(key_scope.encode()).hexdigest()
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT OR IGNORE INTO grid_state VALUES (1, ?, ?, '0', 0)", (fingerprint, symbol))
                row = db.execute("SELECT key_fingerprint, symbol FROM grid_state WHERE singleton = 1").fetchone()
                if tuple(row) != (fingerprint, symbol):
                    raise UsdMObservationError("Grid journal belongs to a different symbol or API identity")
                self._verify_margin_binding(db)

    def _verify_margin_binding(self, db):
        admission = self._margin_admission
        has_binding = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'shared_margin_binding'"
        ).fetchone()
        if admission is None:
            if has_binding:
                raise UsdMObservationError("An enrolled grid journal requires its shared margin admission after restart")
            return
        reservations = admission.reservations
        binding = (str(reservations.path.resolve()), reservations.account_scope, reservations.environment)
        db.execute("""CREATE TABLE IF NOT EXISTS shared_margin_binding (
                   singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                   wallet_path TEXT NOT NULL, account_scope TEXT NOT NULL, environment TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO shared_margin_binding VALUES (1, ?, ?, ?)", binding)
        existing = db.execute(
            "SELECT wallet_path, account_scope, environment FROM shared_margin_binding WHERE singleton = 1"
        ).fetchone()
        if tuple(existing) != binding:
            raise UsdMObservationError("The grid journal is enrolled in a different shared margin ledger")

    def _connect(self):
        db = sqlite3.connect(self._path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    @contextmanager
    def _transaction(self, *, write=False):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    @staticmethod
    def _state(db):
        row = db.execute("SELECT quantity, revision FROM grid_state WHERE singleton = 1").fetchone()
        return Decimal(row["quantity"]), row["revision"]

    @staticmethod
    def _order(db, client_id):
        row = db.execute("SELECT * FROM orders WHERE client_id = ?", (client_id,)).fetchone()
        if row is None:
            raise UsdMObservationError("Grid journal has no matching order intent")
        fills = []
        for stored in db.execute("SELECT receipt FROM fills WHERE client_id = ? ORDER BY trade_id", (client_id,)):
            fill = json.loads(stored["receipt"])
            for field in ("quantity", "price", "commission", "realized_pnl"):
                fill[field] = Decimal(fill[field])
            fills.append(UsdMLimitFill(**fill))
        stored = json.loads(row["intent"])
        cancel_requested_at_ms = None
        if stored.get("format") == "intent_with_strategy_state":
            intent, strategy_state = stored["intent"], stored["strategy_state"]
            cancel_requested_at_ms = stored.get("cancel_requested_at_ms")
        else:
            intent, strategy_state = stored, None
        return GridOrderRecord(intent, row["broker_order_id"], row["status"], bool(row["released"]), tuple(fills),
                               strategy_state, cancel_requested_at_ms)

    def order(self, client_id: str) -> GridOrderRecord:
        with self._transaction() as db:
            return self._order(db, client_id)

    def find_order(self, client_id: str) -> GridOrderRecord | None:
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM orders WHERE client_id = ?", (client_id,)).fetchone() is None:
                return None
            return self._order(db, client_id)

    def abandon_unsent(self, client_id: str, *, expired_at_ms: int | None = None) -> None:
        """Expire a local staged intent that has no submission claim."""
        with self._transaction(write=True) as db:
            order = self._order(db, client_id)
            if order.released and order.status == "UNSENT_EXPIRED":
                return
            admission = self._margin_admission
            if (order.status != "UNKNOWN" or order.broker_order_id is not None
                    or (admission is not None and order.intent["side"] == "BUY"
                        and admission.reservations.pending_client_id("leo", self.symbol) == client_id)):
                raise UsdMObservationError("Cannot abandon an intent that may have reached Binance")
            state = order.strategy_state
            if expired_at_ms is not None:
                state = dict(state or {})
                expiry = state.get("runtime_expiry_ms")
                if type(expired_at_ms) is not int or expiry is None or expired_at_ms < int(expiry):
                    raise UsdMObservationError("The staged intent has not reached its recorded runtime expiry")
                state["runtime_expired_unsent"] = "true"
            intent = _intent_payload(dict(order.intent), state, order.cancel_requested_at_ms)
            db.execute("UPDATE orders SET status = 'UNSENT_EXPIRED', released = 1, intent = ? WHERE client_id = ?",
                       (json.dumps(intent, sort_keys=True), client_id))
            db.execute("UPDATE grid_state SET revision = revision + 1 WHERE singleton = 1")

    def record_intent(self, intent: Mapping[str, str], *, known_order_id: int | None = None,
                      strategy_state: Mapping[str, str] | None = None) -> GridOrderRecord:
        """Reserve one entry or reduction role before an order can go missing."""
        fields = dict(intent)
        pending = reconcile_usdm_limit_order(fields, _ZERO, None, known_order_id=known_order_id)
        if (fields["symbol"] != self.symbol
                or (fields["side"], fields.get("reduceOnly", "false")) not in {("BUY", "false"), ("SELL", "true")}):
            raise UsdMObservationError("Grid journal permits only long entries and reduce-only exits")
        client_id = fields["newClientOrderId"]
        if self._mainnet_enabled and (
            known_order_id is not None or not re.fullmatch(r"leo-[0-9a-f]{28}", client_id)
        ):
            raise UsdMObservationError("Leo mainnet requires a native client ID and journal-owned submission")
        context = dict(strategy_state) if strategy_state is not None else None
        if context is not None and any(not isinstance(key, str) or not isinstance(value, str) for key, value in context.items()):
            raise UsdMObservationError("Grid order strategy state requires text keys and values")
        payload = _intent_payload(fields, context)
        with self._transaction(write=True) as db:
            if db.execute("SELECT 1 FROM orders WHERE client_id = ?", (client_id,)).fetchone():
                current = self._order(db, client_id)
                if (current.intent != fields or (known_order_id is not None and current.broker_order_id != known_order_id)
                        or (context is not None and current.strategy_state != context)):
                    raise UsdMObservationError("Grid client order ID already identifies a different order")
                return current
            quantity, _ = self._state(db)
            if pending.remaining_reduction_reservation > quantity:
                raise UsdMObservationError("Grid reduction exceeds the durable filled long")
            try:
                db.execute("INSERT INTO orders VALUES (?, ?, ?, ?, 'UNKNOWN', 0)",
                           (client_id, fields["side"], json.dumps(payload, sort_keys=True), known_order_id))
            except sqlite3.IntegrityError as error:
                raise UsdMObservationError("Grid side remains reserved or the venue order ID is already owned") from error
            db.execute("UPDATE grid_state SET revision = revision + 1 WHERE singleton = 1")
            return self._order(db, client_id)

    def reconcile(self, client_id: str) -> GridOrderRecord:
        """Read the venue without holding a write lock, then atomically apply its evidence."""
        old = self.order(client_id)
        if old.released:
            self._reconcile_margin_safely(client_id)
            return old
        broker_id = old.broker_order_id
        if broker_id is None:
            located = sdk.read_usdm_limit_order_recovery(self._config, old.intent, old.executed)
            if located.status == "UNKNOWN":
                return self.order(client_id)
            broker_id = located.broker_order_id
        evidence = sdk.read_usdm_limit_order_fill_evidence(self._config, old.intent, old.fills, known_order_id=broker_id)
        current = self._commit(client_id, old, evidence)
        if current.released:
            self._reconcile_margin_safely(client_id)
        return current

    def _reconcile_margin_safely(self, client_id: str) -> None:
        try:
            self._reconcile_margin(client_id)
        except (UsdMObservationError, sdk._require_ccxt().BaseError) as error:
            logger.warning("%s shared margin is awaiting a wallet read (%s)", self.symbol, type(error).__name__)

    def _reconcile_margin(self, client_id: str) -> None:
        admission = self._margin_admission
        if admission is None or admission.reservations.pending_client_id("leo", self.symbol) != client_id:
            return
        reservations = admission.reservations
        with self._transaction(write=True) as db:
            order = self._order(db, client_id)
            if not order.released or order.intent["side"] != "BUY":
                return
            if order.executed:
                quantity, _ = self._state(db)
                latest_fill = db.execute("SELECT MAX(json_extract(receipt, '$.timestamp_ms')) FROM fills").fetchone()[0]
                if not sdk.read_usdm_shared_margin_coverage(
                    self._config, reservations.account_scope, self.symbol, quantity, latest_fill,
                ):
                    return
                outcome = "margin_visible_in_wallet"
            else:
                sdk.read_usdm_shared_margin_balance(self._config, reservations.account_scope)
                outcome = "terminal_without_exposure"
            reservations.reconcile("leo", UsdMMarginReconciliation(
                reservations.account_scope, reservations.environment, client_id, self.symbol, outcome,
            ))

    def submit_demo_limit(self, client_id: str) -> GridOrderRecord:
        """Claim one network submission of a previously recorded demo order."""
        return self._submit_limit(client_id, sdk.usdm_demo_order_exchange(self._config))

    def submit_limit(self, client_id: str) -> GridOrderRecord:
        """Dispatch through the order journal's enrolled venue."""
        try:
            if not self._mainnet_enabled:
                return self.submit_demo_limit(client_id)
            preparation = self._take_root_preparation(client_id)
            exchange = (
                preparation.transport if preparation is not None
                else self._mainnet_exchange(allow_negative=True)
            )
            return self._submit_limit(client_id, exchange, preparation=preparation)
        except (_PassiveContinuationChanged, _StagedEntryChanged):
            self.abandon_unsent(client_id)
            return self.order(client_id)
        except UsdMEntryBudgetExceeded:
            if self._mainnet_enabled:
                self.abandon_unsent(client_id)
            raise

    def _mainnet_exchange(self, *, allow_negative: bool = False):
        return sdk._leo_mainnet_transport(
            self._config, self._margin_admission.reservations.account_scope, allow_negative=allow_negative,
        )

    def _take_root_preparation(self, client_id):
        prepared = self._prepared_root
        if prepared is None:
            return None
        with self._transaction() as db:
            order = self._order(db, client_id)
            context = order.strategy_state or {}
            if (order.intent["side"] != "BUY" or "root_quote_minute_boundary_ms" not in context
                    or context.get("continues_root") == "true"):
                return None
            self._prepared_root = None
            now = time_ns() // 1_000_000
            if (context.get("runtime_decision_ms") == str(prepared.decision_ms)
                    and prepared.decision_ms <= now < prepared.decision_ms + LEO_ROOT_PREPARATION_MS
                    and self._state(db) == (_ZERO, prepared.revision + 1)
                    and order.status == "UNKNOWN" and order.broker_order_id is None):
                return prepared
        return None

    def _mainnet_order_margin(self, exchange, order, preparation):
        fields = order.intent
        increasing = fields["side"] == "BUY"
        requirements = None
        if increasing:
            self._require_mainnet_entry_route()
            requirements = UsdMGridAccountRequirements(LEO_ACCOUNT_REQUIREMENTS.leverage, self._margin_admission.margin_type)
        context = order.strategy_state or {}
        fresh_root = increasing and "root_quote_minute_boundary_ms" in context and context.get("continues_root") != "true"
        try:
            state, _, account_config = self._startup(
                include_history=False, staged_client_id=fields["newClientOrderId"],
                account_requirements=requirements, prepared_root=preparation, exchange=exchange,
            )
        except UsdMGridMarginModeError as error:
            if self._margin_admission.margin_type == "ISOLATED":
                raise UsdMEntryBudgetExceeded(str(error)) from error
            raise
        if not increasing:
            return _ZERO, account_config
        if fresh_root and (state.quantity or state.open_client_order_ids):
            raise _StagedEntryChanged("A fresh Leo root requires a flat position and no working orders")
        expected_inventory = context.get("runtime_entry_inventory")
        if expected_inventory is not None and state.quantity != nonnegative_decimal(expected_inventory):
            raise _StagedEntryChanged("Reconciled inventory changed after the Leo increase was staged")
        if expected_inventory is None and "runtime_decision_ms" in context:
            # Read recovered SELL fills for staged intents written by older workers.
            with self._transaction() as db:
                newer_exit = db.execute(
                    "SELECT 1 FROM fills JOIN orders USING (client_id) "
                    "WHERE orders.side = 'SELL' AND json_extract(fills.receipt, '$.timestamp_ms') > ? "
                    "LIMIT 1",
                    (int(context["runtime_decision_ms"]),),
                ).fetchone()
            if newer_exit is not None:
                raise _StagedEntryChanged("A reconciled exit superseded the staged Leo increase")
        self._verify_passive_continuation(order, state)
        quote = exchange.fapipublic_get_premiumindex({"symbol": self.symbol})
        if not isinstance(quote, Mapping) or quote.get("symbol") != self.symbol:
            raise UsdMObservationError("Leo mainnet mark price does not belong to HYPEUSDT")
        mark = nonnegative_decimal(quote.get("markPrice"))
        price, quantity = Decimal(fields["price"]), Decimal(fields["quantity"])
        notional = (state.quantity + quantity) * max(mark, price)
        if not mark or notional > state.max_notional_value:
            raise UsdMObservationError("Leo mainnet would exceed the signed HYPEUSDT notional limit")
        cap = self._margin_admission.max_position_notional_usdt
        if cap is not None and notional > cap:
            raise UsdMEntryBudgetExceeded("Leo entry would exceed its HYPEUSDT notional budget")
        margin_per_unit = price / requirements.leverage + max(_ZERO, price - mark)
        if fee := self._margin_admission.taker_fee_rate:
            margin_per_unit += max(price, mark) * fee
        return quantity * margin_per_unit, account_config

    @staticmethod
    def _verify_passive_continuation(order, state):
        context = order.strategy_state or {}
        cover_id = context.get("retry_reduction_client_id")
        if cover_id is not None:
            quantity = Decimal(context["retry_position_quantity"])
            if (quantity != state.quantity or quantity != state.reserved_reduction_quantity
                    or cover_id not in state.open_client_order_ids):
                raise _PassiveContinuationChanged("The partial Leo root or its covering reduction changed")

    def _require_mainnet_entry_route(self) -> None:
        if not self._margin_admission.reservations.incumbent_hype_route_active():
            raise UsdMObservationError("Leo mainnet requires verified exclusive HYPEUSDT entry routing")

    def _submission_expired(self, expires):
        return self._mainnet_enabled and expires is not None and time_ns() // 1_000_000 >= int(expires)

    def _check_submission_deadline(self, expires):
        if self._submission_expired(expires):
            raise UsdMObservationError("The staged Leo intent expired before the mainnet submission")

    def _mainnet_send_blocker(self, fields, expires, remaining_margin):
        if self._submission_expired(expires):
            return "runtime_expired_unsent"
        if fields["side"] == "BUY" and not self._margin_admission.reservations.incumbent_hype_route_active():
            return "runtime_route_revoked_unsent"
        if remaining_margin is not None:
            try:
                if self._margin_admission.incumbent_reserve() > remaining_margin:
                    return "runtime_nfi_reserve_increased_unsent"
            except UsdMEntryBudgetExceeded:
                return "runtime_nfi_reserve_unavailable_unsent"
        return None

    def _available_entry_margin(self, expires, exchange, account_config):
        scope = self._margin_admission.reservations.account_scope
        if self._mainnet_enabled:
            # The just-verified gateway snapshot already contains signed account
            # settings. Read the balance under the reservation lock as before.
            balance = verified_available_usdt(
                account_config, exchange.fapiprivatev3_get_balance(), scope, "mainnet",
                allow_negative=True,
            )
        else:
            balance = sdk.read_usdm_shared_margin_balance(self._config, scope, allow_negative=True)
        if self._mainnet_enabled:
            self._require_mainnet_entry_route()
        self._check_submission_deadline(expires)
        if self._mainnet_enabled and balance < 0:
            raise UsdMEntryBudgetExceeded("The signed wallet has negative available margin")
        return balance

    def _submit_limit(self, client_id: str, exchange, *, preparation: _PreparedLeoRoot | None = None) -> GridOrderRecord:
        admission = self._margin_admission
        remaining_margin = None

        def read_floor(remaining):
            nonlocal remaining_margin
            remaining_margin = remaining
            return admission.incumbent_reserve()

        if admission is not None and self.order(client_id).intent["side"] == "BUY":
            previous = admission.reservations.pending_client_id("leo", self.symbol)
            if previous is not None and previous != client_id:
                self._reconcile_margin(previous)
        required = {"symbol", "newClientOrderId", "positionSide", "type", "side", "price", "quantity", "timeInForce"}
        with self._transaction(write=True) as db:
            order = self._order(db, client_id)
            fields = order.intent
            if (not required <= fields.keys() or fields.keys() - required - {"reduceOnly"}
                    or fields["timeInForce"] not in {"GTC", "GTX", "IOC"}):
                raise UsdMObservationError("Grid submission requires an explicit USD-M limit order and time in force")
            send = order.status == "UNKNOWN" and order.broker_order_id is None
            if send:
                admitted = True
                expires = (order.strategy_state or {}).get("runtime_expiry_ms")
                self._check_submission_deadline(expires)
                minimum_margin, account_config = (
                    self._mainnet_order_margin(exchange, order, preparation)
                    if self._mainnet_enabled else (_ZERO, None)
                )
                if not self._mainnet_enabled and (order.strategy_state or {}).get("retry_reduction_client_id"):
                    state, _, _ = self._startup(include_history=False, staged_client_id=client_id)
                    self._verify_passive_continuation(order, state)
                self._check_submission_deadline(expires)
                if self._margin_admission is not None and fields["side"] == "BUY":
                    admission = self._margin_admission
                    margin = minimum_margin
                    if admission.taker_fee_rate is None:
                        margin = max(margin, admission.margin_for_intent(fields))
                    admitted = admission.reservations.reserve(
                        client_id, "leo", self.symbol, margin,
                        lambda: self._available_entry_margin(expires, exchange, account_config),
                        minimum_unreserved=read_floor,
                    )
                db.execute("UPDATE orders SET status = 'SUBMITTING' WHERE client_id = ?", (client_id,))
                db.execute("UPDATE grid_state SET revision = revision + 1 WHERE singleton = 1")
                send = admitted
        if send:
            if self._submission_expired(expires):
                # This process owns the claim and has not sent its POST.
                self._finish_unfilled_submission(client_id, "UNSENT_EXPIRED", {"runtime_expired_unsent": "true"})
                return self.reconcile(client_id)
            # If delivery is uncertain, keep the same client ID reserved and recover by signed reads.
            try:
                if self._mainnet_enabled:
                    state = order.strategy_state or {}
                    decision = state.get("runtime_decision_ms", "")
                    trace_root = ("root_quote_minute_boundary_ms" in state and len(decision) == 13
                                  and decision.isascii() and decision.isdecimal())
                    transport_ms = None

                    def check_before_send():
                        nonlocal transport_ms
                        reason = self._mainnet_send_blocker(fields, expires, remaining_margin)
                        if reason is None and trace_root:
                            transport_ms = time_ns() // 1_000_000
                        return reason

                    try:
                        blocker = sdk._post_leo_limit(exchange, fields, check_before_send)
                    finally:
                        if transport_ms is not None:
                            logger.info("Leo root POST tif=%s decision_to_transport_ms=%d transport_elapsed_ms=%d",
                                        fields["timeInForce"], transport_ms - int(decision),
                                        time_ns() // 1_000_000 - transport_ms)
                    if blocker is not None:
                        self._finish_unfilled_submission(client_id, "UNSENT_EXPIRED", {blocker: "true"})
                else:
                    exchange.fapiprivate_post_order({**fields, "newOrderRespType": "ACK"})
            except sdk._require_ccxt().OrderNotFillable as error:
                if fields["timeInForce"] != "GTX" or not self._is_post_only_rejection(error):
                    raise
                self._finish_unfilled_submission(client_id, "REJECTED", {
                    "binance_rejection_code": "-5022",
                    "rejection_observed_ms": str(time_ns() // 1_000_000),
                })
        return self.reconcile(client_id)

    @staticmethod
    def _is_post_only_rejection(error):
        # CCXT preserves the exchange's JSON response after its exchange ID.
        try:
            payload = json.loads(str(error).partition(" ")[2])
        except json.JSONDecodeError:
            return False
        return isinstance(payload, dict) and payload.get("code") in (-5022, "-5022")

    def _finish_unfilled_submission(self, client_id, status, strategy_update):
        with self._transaction(write=True) as db:
            order = self._order(db, client_id)
            if order.status != "SUBMITTING" or order.broker_order_id is not None or order.fills:
                raise UsdMObservationError("Proof of unfilled submission conflicts with the grid order journal")
            context = {**(order.strategy_state or {}), **strategy_update}
            payload = _intent_payload(dict(order.intent), context, order.cancel_requested_at_ms)
            db.execute("UPDATE orders SET status = ?, released = 1, intent = ? WHERE client_id = ?",
                       (status, json.dumps(payload, sort_keys=True), client_id))
            db.execute("UPDATE grid_state SET revision = revision + 1 WHERE singleton = 1")

    def cancel_demo_limit(self, client_id: str, *, requested_at_ms: int | None = None) -> GridOrderRecord:
        """Cancel a venue-confirmed owned demo order and verify any final fills."""
        return self._cancel_limit(client_id, sdk.usdm_demo_order_exchange(self._config), requested_at_ms)

    def cancel_limit(self, client_id: str, *, requested_at_ms: int | None = None) -> GridOrderRecord:
        """Cancel an owned order through the journal's enrolled venue."""
        if not self._mainnet_enabled:
            return self.cancel_demo_limit(client_id, requested_at_ms=requested_at_ms)
        return self._cancel_limit(client_id, self._mainnet_exchange(allow_negative=True), requested_at_ms)

    def _cancel_limit(self, client_id, exchange, requested_at_ms):
        if requested_at_ms is not None and (type(requested_at_ms) is not int or requested_at_ms <= 0):
            raise UsdMObservationError("The cancellation request requires a valid clock")
        order = self.reconcile(client_id)
        if order.released:
            return order
        if order.status not in {"NEW", "PARTIALLY_FILLED"} or order.broker_order_id is None:
            raise UsdMObservationError("Grid cancellation requires a confirmed owned order")
        if requested_at_ms is not None and order.cancel_requested_at_ms is None:
            with self._transaction(write=True) as db:
                if self._order(db, client_id) != order:
                    raise UsdMObservationError("Grid order changed before the cancellation request was recorded")
                payload = _intent_payload(dict(order.intent), dict(order.strategy_state) if order.strategy_state is not None else None,
                                          requested_at_ms)
                db.execute("UPDATE orders SET intent = ? WHERE client_id = ?", (json.dumps(payload, sort_keys=True), client_id))
                db.execute("UPDATE grid_state SET revision = revision + 1 WHERE singleton = 1")
        try:
            exchange.fapiprivate_delete_order({"symbol": self.symbol, "orderId": order.broker_order_id})
        except sdk._require_ccxt().OrderNotFound:
            # The order can complete between the final signed read and the cancellation.
            pass
        return self.reconcile(client_id)

    def recover_pending_orders(self, *, cancellation_only: bool = False) -> tuple[GridOrderRecord, ...]:
        """Reconcile every unresolved intent using signed reads after a restart."""
        with self._transaction() as db:
            ids = [row["client_id"] for row in db.execute("SELECT client_id FROM orders WHERE released = 0 ORDER BY rowid")]
            if cancellation_only:
                ids = [client_id for client_id in ids if self._order(db, client_id).cancel_requested_at_ms is not None]
        if self._margin_admission is not None and not cancellation_only:
            unsettled = self._margin_admission.reservations.pending_client_id("leo", self.symbol)
            if unsettled is not None and unsettled not in ids:
                self._reconcile_margin_safely(unsettled)
        return tuple(self.reconcile(client_id) for client_id in ids)

    def _commit(self, client_id: str, old: GridOrderRecord, evidence: UsdMLimitOrderFillEvidence) -> GridOrderRecord:
        recovery = evidence.recovery
        if recovery.status == "UNKNOWN":
            return self.order(client_id)
        delta = sum((fill.quantity for fill in evidence.new_fills), _ZERO)
        if delta != recovery.unreconciled_fill_quantity:
            raise UsdMObservationError("Recovered Binance fills do not cover the order's execution quantity")
        cumulative = old.executed + delta
        fields = old.intent
        reply = {**fields, "clientOrderId": client_id, "orderId": recovery.broker_order_id, "origQty": fields["quantity"],
                 "executedQty": str(cumulative), "reduceOnly": fields["side"] == "SELL", "status": recovery.status}
        complete = reconcile_usdm_limit_order(fields, cumulative, reply, known_order_id=old.broker_order_id)
        with self._transaction(write=True) as db:
            current = self._order(db, client_id)
            if current != old:
                raise UsdMObservationError("Grid order changed during reconciliation, retry the read")
            if not delta and (current.broker_order_id, current.status) == (complete.broker_order_id, complete.status):
                return current
            inventory, _ = self._state(db)
            inventory += -delta if fields["side"] == "SELL" else delta
            if inventory < 0 or complete.remaining_reduction_reservation > inventory:
                raise UsdMObservationError("Recovered order would over-reduce the durable long")
            try:
                db.executemany("INSERT INTO fills VALUES (?, ?, ?)",
                               [(client_id, fill.trade_id, json.dumps(asdict(fill), default=str)) for fill in evidence.new_fills])
                db.execute("UPDATE orders SET broker_order_id = ?, status = ?, released = ? WHERE client_id = ?",
                           (complete.broker_order_id, complete.status, complete.can_release_order, client_id))
            except sqlite3.IntegrityError as error:
                raise UsdMObservationError("Recovered trade or order identity conflicts with the durable journal") from error
            db.execute("UPDATE grid_state SET quantity = ?, revision = revision + 1 WHERE singleton = 1", (str(inventory),))
            return self._order(db, client_id)

    def startup(self) -> UsdMGridStartup:
        """Verify the journal's inventory and working orders against the venue."""
        result, _, _ = self._startup(include_history=False)
        return result

    def startup_with_history(
        self, *, account_requirements: UsdMGridAccountRequirements | None = None,
        staged_client_id: str | None = None,
    ) -> tuple[UsdMGridStartup, tuple[GridOrderRecord, ...]]:
        """Return venue-verified state and the same journal revision's order receipts."""
        result, history, _ = self._startup(
            include_history=True, account_requirements=account_requirements,
            staged_client_id=staged_client_id,
        )
        return result, history

    def prepare_flat_root(self, decision_ms: int) -> bool:
        """Read the first signed snapshot for one upcoming flat-entry decision."""
        self._prepared_root = None
        now = time_ns() // 1_000_000
        if not self._mainnet_enabled or not decision_ms - LEO_ROOT_PREPARATION_MS <= now < decision_ms:
            return False
        admission = self._margin_admission
        reservations = admission.reservations
        if not reservations.incumbent_hype_route_active() or reservations.pending_client_id("leo", self.symbol) is not None:
            return False
        with self._transaction() as db:
            quantity, revision = self._state(db)
            if quantity or db.execute("SELECT 1 FROM orders WHERE released = 0").fetchone():
                return False
        requirements = UsdMGridAccountRequirements(LEO_ACCOUNT_REQUIREMENTS.leverage, admission.margin_type)
        exchange = self._mainnet_exchange()
        snapshot = sdk._observe_usdm_grid_startup(exchange, self.symbol, _ZERO, (), requirements, True)
        with self._transaction() as db:
            if self._state(db) != (_ZERO, revision) or time_ns() // 1_000_000 >= decision_ms:
                return False
        self._prepared_root = _PreparedLeoRoot(decision_ms, revision, requirements, snapshot, exchange)
        return True

    def prepared_flat_history(self, decision_ms: int):
        """Return a ready gate's local history for staging only. Submission rechecks the venue."""
        prepared = self._prepared_root
        if prepared is None or prepared.decision_ms != decision_ms or time_ns() // 1_000_000 < decision_ms:
            return None
        if self._margin_admission.reservations.pending_client_id("leo", self.symbol) is not None:
            return None
        with self._transaction() as db:
            if self._state(db) != (_ZERO, prepared.revision):
                return None
            history = tuple(self._order(db, row["client_id"])
                            for row in db.execute("SELECT client_id FROM orders ORDER BY rowid"))
        return prepared.snapshot.state, history

    def _startup(self, *, include_history: bool, account_requirements: UsdMGridAccountRequirements | None = None,
                 staged_client_id: str | None = None, prepared_root: _PreparedLeoRoot | None = None,
                 exchange=None):
        with self._transaction() as db:
            quantity, revision = self._state(db)
            query = "SELECT client_id FROM orders" if include_history else "SELECT client_id FROM orders WHERE released = 0"
            records = tuple(self._order(db, row["client_id"]) for row in db.execute(query + " ORDER BY rowid"))
            pending = [row for row in records if not row.released]
            if staged_client_id is not None:
                staged = next((row for row in pending if row.intent["newClientOrderId"] == staged_client_id), None)
                if staged is None or staged.status != "UNKNOWN" or staged.broker_order_id is not None:
                    raise UsdMObservationError("Expected a staged order that has never been submitted")
                # Its durable reservation remains, and any unexpected venue order still fails the snapshot check.
                pending.remove(staged)
        if any(row.broker_order_id is None or row.status not in {"NEW", "PARTIALLY_FILLED"} for row in pending):
            raise UsdMObservationError("Grid startup has an unresolved order intent")
        working = [UsdMOwnedLimitOrder(row.intent, row.broker_order_id, row.executed) for row in pending]
        prepared_snapshot = None
        if (prepared_root is not None and not quantity and not pending and revision == prepared_root.revision + 1
                and account_requirements == prepared_root.requirements):
            prepared_snapshot = prepared_root.snapshot
        account_config = None
        if exchange is not None:
            snapshot = sdk._confirm_usdm_grid_startup(
                exchange, self.symbol, quantity, working,
                account_requirements, self._mainnet_enabled, prepared_snapshot,
            )
            result, account_config = snapshot.state, snapshot.account_config
        else:
            result = sdk.read_usdm_grid_startup(
                self._config, self.symbol, quantity, working,
                account_requirements=account_requirements,
                use_account_config_for_mode=self._mainnet_enabled,
            )
        with self._transaction() as db:
            if self._state(db)[1] != revision:
                raise UsdMObservationError("Grid journal changed during startup, retry the read")
        return result, records, account_config
