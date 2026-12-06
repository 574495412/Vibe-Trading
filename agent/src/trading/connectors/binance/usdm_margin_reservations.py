"""Coordinate unconfirmed USD-M order margin in a shared account wallet."""

from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3

from src.trading.connectors.binance.usdm import UsdMObservationError


_SCHEMA = """
CREATE TABLE IF NOT EXISTS wallet_identity (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    account_scope TEXT NOT NULL,
    environment TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS margin_reservations (
    client_id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    symbol TEXT NOT NULL,
    margin TEXT NOT NULL,
    released INTEGER NOT NULL DEFAULT 0
);
"""


@dataclass(frozen=True)
class UsdMMarginReconciliation:
    """Evidence from the account observer after reconciling one client order.

    The observer must identify the order, reconcile its fills, then verify that
    its margin is covered by the account balance or that it can no longer enter.
    A submission acknowledgement by itself cannot produce this evidence.
    """

    account_scope: str
    environment: str
    client_id: str
    symbol: str
    outcome: str


class UsdMEntryBudgetExceeded(UsdMObservationError):
    """The order could not be admitted within the configured entry risk limits."""


class UsdMInsufficientUnreservedMargin(UsdMObservationError):
    """The signed balance and pending claims cannot cover the order."""


def _amount(value: Decimal, *, positive: bool) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0 or (positive and value == 0):
        raise UsdMObservationError("Invalid shared USD-M margin amount")
    return value


def margin_account_scope(environment: str, account_alias: str) -> str:
    """Bind separate API keys to one account using its signed Binance account alias."""
    if environment not in {"demo", "mainnet"} or not isinstance(account_alias, str) or not account_alias:
        raise UsdMObservationError("Missing Binance USD-M account alias")
    return sha256(f"binance:usdm:USDT:{environment}:{account_alias}".encode()).hexdigest()


def verified_available_usdt(config: object, balances: object, account_scope: str, environment: str,
                            *, allow_negative: bool = False) -> Decimal:
    """Check account identity and mode before using the signed free-margin value."""
    if (not isinstance(config, dict) or config.get("dualSidePosition") is not False
            or config.get("multiAssetsMargin") is not False or config.get("canTrade") is not True):
        raise UsdMObservationError("The shared Binance wallet requires single-asset, one-way trading")
    wallet = [row for row in balances if isinstance(row, dict) and row.get("asset") == "USDT"] if isinstance(balances, list) else []
    if len(wallet) != 1:
        raise UsdMObservationError("The signed Binance response did not identify one USDT wallet")
    row, = wallet
    if margin_account_scope(environment, row.get("accountAlias")) != account_scope:
        raise UsdMObservationError("The signed Binance account is not the configured shared wallet")
    try:
        available = Decimal(str(row.get("availableBalance")))
    except InvalidOperation as error:
        raise UsdMObservationError("Invalid signed USD-M available balance") from error
    if allow_negative and available.is_finite():
        return available
    return _amount(available, positive=False)


def wallet_covers_usdm_fills(account: object, symbol: str, quantity: Decimal, fill_time_ms: int,
                            balance_for_admission: Decimal) -> bool:
    """Check that the signed account snapshot reflects the durable position and its latest fill."""
    if not isinstance(account, dict) or type(fill_time_ms) is not int or fill_time_ms <= 0:
        raise UsdMObservationError("Invalid USD-M wallet reconciliation snapshot")
    assets, positions = account.get("assets"), account.get("positions")
    if not isinstance(assets, list) or not isinstance(positions, list):
        raise UsdMObservationError("Missing USD-M account assets or positions")
    usdt = [row for row in assets if isinstance(row, dict) and row.get("asset") == "USDT"]
    if len(usdt) != 1 or type(usdt[0].get("updateTime")) is not int:
        raise UsdMObservationError("Missing USDT account update clock")
    try:
        available = Decimal(str(usdt[0].get("availableBalance")))
    except InvalidOperation as error:
        raise UsdMObservationError("Invalid USD-M account available balance") from error
    if not available.is_finite():
        raise UsdMObservationError("Invalid USD-M account available balance")
    if balance_for_admission > available:
        return False
    matched = [row for row in positions if isinstance(row, dict) and row.get("symbol") == symbol]
    if not matched:
        return quantity == 0 and usdt[0]["updateTime"] >= fill_time_ms
    if len(matched) != 1 or matched[0].get("positionSide") != "BOTH":
        raise UsdMObservationError("Unexpected one-way USD-M wallet position")
    row = matched[0]
    if type(row.get("updateTime")) is not int:
        raise UsdMObservationError("Missing USD-M position update clock")
    try:
        actual = Decimal(str(row.get("positionAmt")))
        margin = Decimal(str(row.get("initialMargin")))
    except InvalidOperation as error:
        raise UsdMObservationError("Invalid signed USD-M wallet position") from error
    if not actual.is_finite():
        raise UsdMObservationError("Invalid signed USD-M wallet position")
    return (actual == quantity and row["updateTime"] >= fill_time_ms
            and bool(_amount(margin, positive=False)) == bool(quantity))


class UsdMSharedMarginReservations:
    """Reserve margin before any wallet participant sends an exposure increase."""

    def __init__(self, path: Path, account_scope: str, environment: str):
        if not account_scope or environment not in {"demo", "mainnet"}:
            raise ValueError("Shared margin requires one explicit USD-M account scope and environment")
        self.path, self.account_scope, self.environment = path, account_scope, environment
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT OR IGNORE INTO wallet_identity VALUES (1, ?, ?)", (account_scope, environment))
                row = db.execute("SELECT account_scope, environment FROM wallet_identity WHERE singleton = 1").fetchone()
                if row != (account_scope, environment):
                    raise UsdMObservationError("Shared margin journal belongs to a different account or environment")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=30)

    @property
    def _hype_route_path(self) -> Path:
        if self.environment != "mainnet":
            raise UsdMObservationError("Exclusive HYPE routing requires a mainnet wallet")
        path = self.path.resolve()
        return path.with_name(path.name + ".hype-route")

    def hold_incumbent_hype_route(self):
        """Hold the server-local route only while the incumbent is enforcing it."""
        return self._exclusive_lock(self._hype_route_path, "Another worker already owns the incumbent HYPE route")

    def hold_leo_worker(self):
        """Keep one runtime per wallet, including across separate journal paths."""
        return self._exclusive_lock(self._hype_route_path.with_suffix(".leo-worker"),
                                    "Another worker already owns Leo for this wallet")

    @staticmethod
    @contextmanager
    def _exclusive_lock(path, message):
        from fcntl import LOCK_EX, LOCK_NB, flock

        descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o660)
        try:
            try:
                flock(descriptor, LOCK_EX | LOCK_NB)
            except BlockingIOError as error:
                raise UsdMObservationError(message) from error
            yield
        finally:
            os.close(descriptor)

    def incumbent_hype_route_active(self) -> bool:
        """Read live proof of the route, distinguishing an unlocked file left by a restart."""
        from fcntl import LOCK_NB, LOCK_SH, flock

        try:
            descriptor = os.open(self._hype_route_path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return False
        try:
            try:
                flock(descriptor, LOCK_SH | LOCK_NB)
            except BlockingIOError:
                return True
            return False
        finally:
            os.close(descriptor)

    @contextmanager
    def _write(self):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def reserve(self, client_id: str, owner: str, symbol: str, margin: Decimal,
                available_margin: Callable[[], Decimal], *,
                minimum_unreserved: Decimal | Callable[[Decimal], Decimal] = Decimal(0),
                covered_leo_margin: Callable[[str, Decimal], Decimal] | None = None) -> bool:
        """Acquire a single submission claim using a fresh available balance read.

        Return false for a previously claimed identical intent. The caller
        must reconcile that client ID instead of sending the intent again.
        The account observer must read available balance from the same wallet.
        A positive floor must still be available after this claim and pending claims.
        A callback reads the current floor under the lock and receives that remaining balance.
        The incumbent may verify how much of a working Leo order is already
        debited in the signed wallet when the conservative calculation fails.
        """
        if (not client_id or not re.fullmatch(r"[A-Z0-9_]{1,30}", symbol)
                or owner not in {"leo", "incumbent"}):
            raise UsdMObservationError("Shared margin requires an identified wallet participant and order")
        if (symbol == "HYPEUSDT") != (owner == "leo"):
            raise UsdMObservationError("The wallet participant does not own new orders for this symbol")
        margin = _amount(margin, positive=True)
        if not callable(minimum_unreserved):
            _amount(minimum_unreserved, positive=False)
        with self._write() as db:
            existing = db.execute("SELECT owner, symbol, margin FROM margin_reservations WHERE client_id = ?", (client_id,)).fetchone()
            if existing is not None:
                if (existing[0], existing[1], Decimal(existing[2])) != (owner, symbol, margin):
                    raise UsdMObservationError("The client order ID already claims a different margin reservation")
                return False
            if db.execute("SELECT 1 FROM margin_reservations WHERE symbol = ? AND released = 0", (symbol,)).fetchone():
                raise UsdMObservationError("An increase for this USD-M symbol is still awaiting wallet reconciliation")
            available = _amount(available_margin(), positive=False)
            claims = db.execute(
                "SELECT client_id, owner, symbol, margin FROM margin_reservations WHERE released = 0"
            ).fetchall()
            pending = sum((Decimal(row[3]) for row in claims), Decimal(0))
            remaining = available - pending - margin
            if remaining < 0 and owner == "incumbent" and covered_leo_margin is not None:
                for pending_id, claimant, contract, reserved in claims:
                    if (claimant, contract) == ("leo", "HYPEUSDT"):
                        credit = _amount(covered_leo_margin(pending_id, available), positive=False)
                        remaining += min(credit, Decimal(reserved))
            floor = minimum_unreserved(remaining) if callable(minimum_unreserved) else minimum_unreserved
            floor = _amount(floor, positive=False)
            if floor and remaining < floor:
                raise UsdMEntryBudgetExceeded("Leo entry would consume reserved NFI margin")
            if remaining < 0:
                raise UsdMInsufficientUnreservedMargin("Shared USD-M wallet has insufficient unreserved margin")
            db.execute("INSERT INTO margin_reservations (client_id, owner, symbol, margin) VALUES (?, ?, ?, ?)",
                       (client_id, owner, symbol, str(margin)))
            return True

    def reconcile(self, owner: str, evidence: UsdMMarginReconciliation) -> None:
        if (evidence.account_scope, evidence.environment) != (self.account_scope, self.environment):
            raise UsdMObservationError("The margin observation belongs to a different wallet")
        if evidence.outcome not in {"margin_visible_in_wallet", "terminal_without_exposure"}:
            raise UsdMObservationError("The wallet has not reconciled the order margin")
        with self._write() as db:
            row = db.execute("SELECT owner, symbol FROM margin_reservations WHERE client_id = ?", (evidence.client_id,)).fetchone()
            if row != (owner, evidence.symbol):
                raise UsdMObservationError("The margin observation does not identify the owned reservation")
            db.execute("UPDATE margin_reservations SET released = 1 WHERE client_id = ?", (evidence.client_id,))

    def pending_client_id(self, owner: str, symbol: str) -> str | None:
        """Read the existing claim for targeted venue reconciliation."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT client_id FROM margin_reservations WHERE owner = ? AND symbol = ? AND released = 0",
                (owner, symbol),
            ).fetchall()
        if len(rows) > 1:
            raise UsdMObservationError("Multiple unresolved margin reservations require reconciliation")
        return rows[0][0] if rows else None

    def pending_margin(self) -> Decimal:
        """Read the outstanding local claims for an indicative sizing decision."""
        with closing(self._connect()) as db:
            return sum((Decimal(row[0]) for row in db.execute(
                "SELECT margin FROM margin_reservations WHERE released = 0"
            )), Decimal(0))
