"""Global equity (US / HK / Canada / UK) backtest engine.

Market rules:
  US:
    - T+0, long/short allowed
    - Zero commission (retail brokers)
    - Fractional shares supported (round to 0.01)
    - Low slippage (high liquidity)
  HK:
    - T+0, long/short allowed
    - Stamp tax 0.1% bilateral + levies
    - Board-lot rounding per symbol from ``hk_lot_sizes``; 100 shares otherwise
    - Higher slippage than US
  Canada (TSX / TSX Venture):
    - Same-session round trips and long/short orders supported
    - Whole shares; odd and mixed lots remain executable
    - Broker commission and slippage are config-driven
    - Official TSX/TSXV price-increment grid is applied to fills
  UK (LSE, GBP/GBp-quoted lines only):
    - Same-session round trips and long/short orders supported
    - Whole shares
    - Config-driven slippage
    - SDRT charged on purchases

India (NSE/BSE) is handled by the dedicated ``backtest.engines.india_equity``
``IndiaEquityEngine`` (T+1 delivery, circuit bands, STT/stamp/GST stack).
"""

from __future__ import annotations

import logging
import math
from dataclasses import replace
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import pandas as pd

from backtest.engines.base import BaseEngine
from backtest.engines.us_cash_account import USCashAccountMixin
from backtest.engines.equity_profit_guard import EquityProfitGuardMixin
from backtest.engines.entry_feasibility import EntryFeasibilityMixin
from backtest.engines.cash_day_orders import CashDayOrdersMixin

logger = logging.getLogger(__name__)

#: Board lot used for an HK symbol the run has no lot size for.
_DEFAULT_HK_BOARD_LOT = 100


def _hk_lot_key(symbol: Any) -> str:
    """Normalise an HK symbol so ``00700.HK``, ``0700.HK`` and ``700.hk`` match.

    Args:
        symbol: Symbol as written in config or carried by the data.

    Returns:
        Upper-cased symbol in the loaders' four-digit spelling (``0700.HK``);
        five-digit codes such as ``80700.HK`` keep all five digits.
    """
    head, sep, tail = str(symbol).strip().upper().partition(".")
    return f"{head.lstrip('0').zfill(4)}{sep}{tail}"


class GlobalEquityEngine(CashDayOrdersMixin, EntryFeasibilityMixin, EquityProfitGuardMixin, USCashAccountMixin, BaseEngine):
    """US / HK / Canada / UK equity engine selected by *market*.

    Config keys:
      - slippage_us: default 0.0005
      - us_whole_shares: opt-in integer share sizing, default False
      - us_commission: configurable US notional commission rate, default 0
      - us_minimum_fee: minimum per nonzero US fill, default 0
      - us_complete_buy_allocation: opt-in fee-aware whole-share residual fill
      - slippage_hk: default 0.001
      - hk_stamp_tax: default 0.001 (0.1% bilateral)
      - hk_commission: default 0.00015 (万1.5)
      - hk_levy: default 0.0000565 (SFC + FRC)
      - hk_settlement: default 0.00002 (CCASS)
      - entry_feasibility: opt-in local HK cash entry planning before ranked
        slot selection. Requires an actual-holdings selector, explicit lots and
        entry_feasibility_slot_weight. Held names are exempt; native cash and
        capacity fitting still apply after selection. Default False.
      - hk_lot_sizes: ``{symbol: board lot}``. HK board lots are set per
        issuer, so a flat 100 mis-sizes most names. Any HK symbol missing
        from the table falls back to 100 and is reported in the run metrics
        under ``lot_assumptions``, including runs with no table.
      - hk_dividend_contract: default "legacy". "timed_v1" requires native HK
        cash accounting and explicit timed dividend declarations, tax scenarios,
        payment notices and final conversion evidence. Observed USD/CNY FX in
        hk_dividend_fx_observations becomes usable strictly after known_date;
        estimates stay locked until evidenced payment and conversion. This is
        a local research contract, not broker receipt or custody validation.
      - slippage_ca: defaults to slippage_us
      - ca_commission: broker commission rate, default 0.0
      - slippage_uk: defaults to slippage_us
      - uk_stamp_tax: default 0.005 (0.5% Stamp Duty Reserve Tax on
        purchases only; chargeable on the buyer, paid on buying to close
        short positions too)
    """

    def __init__(self, config: dict, market: str = "us"):
        config = {**config, "leverage": config.get("leverage", 1.0)}
        super().__init__(config)
        self.market = market
        if (self.hk_cash_account and market != "hk") or (self.us_cash_account and market != "us"):
            raise ValueError("cash contract does not match execution market")

        # US defaults
        self.slippage_us: float = config.get("slippage_us", 0.0005)
        self.us_whole_shares = config.get("us_whole_shares", False)
        if not isinstance(self.us_whole_shares, bool):
            raise ValueError("us_whole_shares must be a boolean")
        self.us_commission = config.get("us_commission", 0.0)
        self.us_minimum_fee = config.get("us_minimum_fee", 0.0)
        self.us_complete_buy_allocation = config.get("us_complete_buy_allocation", False)
        if not isinstance(self.us_complete_buy_allocation, bool):
            raise ValueError("us_complete_buy_allocation must be a boolean")
        if self.us_complete_buy_allocation and (market != "us" or not self.us_whole_shares):
            raise ValueError("US allocation completion requires US whole shares")
        for name, value in (("us_commission", self.us_commission),
                            ("us_minimum_fee", self.us_minimum_fee)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite nonnegative number")
        # HK defaults
        self.slippage_hk: float = config.get("slippage_hk", 0.001)
        self.hk_stamp_tax: float = config.get("hk_stamp_tax", 0.001)
        self.hk_commission: float = config.get("hk_commission", 0.00015)
        self.hk_levy: float = config.get("hk_levy", 0.0000565)
        self.hk_settlement: float = config.get("hk_settlement", 0.00002)
        self.hk_require_explicit_lots = config.get("hk_require_explicit_lots", False)
        if not isinstance(self.hk_require_explicit_lots, bool):
            raise ValueError("hk_require_explicit_lots must be boolean")
        if self.hk_require_explicit_lots:
            for symbol, value in (config.get("hk_lot_sizes") or {}).items():
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0 or value != int(value):
                    raise ValueError(f"invalid explicit HK lot: {symbol}")
        self.hk_all_in_fee_bps = config.get("hk_all_in_fee_bps")
        self.hk_minimum_fee = config.get("hk_minimum_fee", 0.0)
        for key, value in (("hk_all_in_fee_bps", self.hk_all_in_fee_bps), ("hk_minimum_fee", self.hk_minimum_fee)):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0):
                raise ValueError(f"{key} must be finite and nonnegative")
        self.equity_max_previous_volume_fraction = config.get("equity_max_previous_volume_fraction")
        value = self.equity_max_previous_volume_fraction
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= 1):
            raise ValueError("equity_max_previous_volume_fraction must be in (0, 1]")
        self._capacity_frames = {}
        self._capacity_used = {}
        self.hk_capacity_execution = config.get("hk_capacity_execution", "strict")
        if self.hk_capacity_execution not in {"strict", "partial"}:
            raise ValueError("hk_capacity_execution must be strict or partial")
        if self.hk_capacity_execution == "partial" and (
            not self.hk_cash_account or market != "hk" or value is None
            or self.position_adjustment != "rebalance"
        ):
            raise ValueError("partial capacity requires HK cash rebalance and a volume fraction")
        self._capacity_decisions = []
        self.hk_lot_sizes: dict[str, int] = {
            _hk_lot_key(k): int(v)
            for k, v in (config.get("hk_lot_sizes") or {}).items()
        }
        from backtest.engines.hk_lot_reductions import validate_reductions
        self.hk_board_lot_reductions = validate_reductions(
            config.get("hk_board_lot_reductions", []), self.hk_lot_sizes,
            enabled=market == "hk" and self.hk_cash_account and self.hk_require_explicit_lots
            and self.position_adjustment == "rebalance" and str(config.get("interval", "1D")).upper() == "1D",
        )
        self.lot_assumptions: dict[str, int] = {}
        # Canada defaults. Commission varies by broker, so the model exposes a
        # rate instead of inventing an exchange-wide charge.
        self.slippage_ca: float = config.get("slippage_ca", self.slippage_us)
        self.ca_commission: float = config.get("ca_commission", 0.0)
        # UK defaults. LSE has no broker-commission model; the exchange-level
        # cost is SDRT: 0.5% on the buyer of Main Market equities, rounded to
        # the nearest penny (FA86/S99(13); exact ½p rounds up). Exemptions —
        # qualifying UCITS ETFs, AIM shares, gilts, new issues — are the
        # caller's concern; this engine applies the statutory Main Market rate.
        self.slippage_uk: float = config.get("slippage_uk", self.slippage_us)
        self.uk_stamp_tax: float = config.get("uk_stamp_tax", 0.005)

    def can_execute(self, symbol: str, direction: int, bar: pd.Series) -> bool:
        """Allow same-session trading in both directions for every market."""
        if self.hk_cash_account and self._observed_halt(symbol, getattr(self, "_bar_ts", None)):
            return False
        if self.hk_capacity_execution == "partial" and float(bar.get("volume", 0)) <= 0:
            return False
        if self.cash_account_enabled and (direction < 0 or symbol in self._terminated):
            return False
        pending = self._pending_child_sales.get(symbol)
        if self.cash_account_enabled and pending and self._bar_ts <= pending["date"]:
            return False
        return True

    def before_rebalance_bar(self, timestamp, data_map, codes):
        self._capacity_frames = data_map
        return super().before_rebalance_bar(timestamp, data_map, codes)

    def _partial_capacity_limit(self, symbol, timestamp):
        """Prior union session volume only; a resumption cannot reuse old volume."""
        frame = self._capacity_frames.get(symbol)
        if frame is None or timestamp not in frame.index or "volume" not in frame:
            raise ValueError(f"UNKNOWN_CAPACITY_DATA:{symbol}:{timestamp}")
        previous = self._settlement_days[self._settlement_days < timestamp]
        if not len(previous) or previous[-1] not in frame.index:
            return 0.0
        volume = float(frame.loc[previous[-1], "volume"])
        current = float(frame.loc[timestamp, "volume"])
        if not math.isfinite(volume) or not math.isfinite(current) or volume < 0 or current < 0:
            raise ValueError(f"UNKNOWN_CAPACITY_VOLUME:{symbol}:{timestamp}")
        return volume * self.equity_max_previous_volume_fraction if current > 0 else 0.0

    def constrain_rebalance_orders(self, reductions, opens, timestamp):
        reductions, opens = super().constrain_rebalance_orders(reductions, opens, timestamp)
        if self.hk_capacity_execution != "partial":
            return reductions, opens
        clipped_reductions, clipped_opens = [], []
        reserved = {}

        def admitted(symbol, requested, side):
            limit = self._partial_capacity_limit(symbol, timestamp)
            used = self._capacity_used.get((symbol, timestamp), 0.0) + reserved.get(symbol, 0.0)
            self._active_symbol = symbol
            size = min(requested, self.round_size(max(0.0, limit - used), 1.0))
            reserved[symbol] = reserved.get(symbol, 0.0) + size
            self._capacity_decisions.append({"date": str(timestamp.date()), "symbol": symbol,
                "side": side, "requested_quantity": requested, "admitted_quantity": size,
                "unfilled_quantity": requested - size, "prior_session_limit": limit,
                "retry": "cancel_day_order_recompute_at_next_scheduled_rebalance"})
            return size

        for order in reductions:
            size = admitted(order.before.symbol, order.before.size - order.target_size, "sell")
            if size > 0:
                clipped_reductions.append(self._plan_reduction(order.before, order.before.size - size, order.price))
        for order in opens:
            size = admitted(order.symbol, order.size, "buy")
            if size > 0:
                clipped_opens.append(replace(order, size=size,
                    margin=self._calc_margin(order.symbol, size, order.price, order.leverage),
                    commission=self.calc_commission(size, order.price, order.direction, True)))
        return clipped_reductions, clipped_opens

    def can_liquidate_at_end(self, symbol, timestamp):
        permitted = super().can_liquidate_at_end(symbol, timestamp)
        if self.hk_capacity_execution == "partial":
            limit = self._partial_capacity_limit(symbol, timestamp)
            used = self._capacity_used.get((symbol, timestamp), 0.0)
            if self.positions[symbol].size > limit - used + 1e-8:
                raise ValueError(f"UNLIQUIDATED_TERMINAL_CAPACITY:{symbol}:{timestamp.date()}")
        return permitted

    def _record_fill(self, **kwargs):
        """Fail the research run on unavailable volume or a capacity breach.

        This opt-in guard admits only fully supported native fills; it does
        not simulate partial intraday fills. A breach aborts the backtest,
        whose partial state must never be promoted as economic evidence.
        """
        fraction = self.equity_max_previous_volume_fraction
        if fraction is not None:
            symbol, timestamp = kwargs["symbol"], kwargs["timestamp"]
            frame = self._capacity_frames.get(symbol)
            if frame is None or timestamp not in frame.index or "volume" not in frame:
                raise ValueError(f"UNKNOWN_CAPACITY_DATA:{symbol}:{timestamp}")
            if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
                raise ValueError(f"UNKNOWN_CAPACITY_INDEX:{symbol}")
            loc = frame.index.get_loc(timestamp)
            if loc == 0:
                raise ValueError(f"UNKNOWN_CAPACITY_PREVIOUS_BAR:{symbol}:{timestamp}")
            previous, current = float(frame.iloc[loc - 1]["volume"]), float(frame.iloc[loc]["volume"])
            if not math.isfinite(previous) or not math.isfinite(current) or previous <= 0 or current <= 0:
                raise ValueError(f"UNKNOWN_CAPACITY_VOLUME:{symbol}:{timestamp}")
            key = (symbol, timestamp)
            used = self._capacity_used.get(key, 0.0) + abs(kwargs["signed_quantity"])
            limit = self._partial_capacity_limit(symbol, timestamp) if self.hk_capacity_execution == "partial" else previous * fraction
            if used > limit + 1e-8:
                raise ValueError(f"UNKNOWN_CAPACITY_LIMIT:{symbol}:{timestamp}:quantity={used}:limit={previous * fraction}")
            self._capacity_used[key] = used
        return super()._record_fill(**kwargs)

    def _write_artifacts(self, run_dir, *args, **kwargs):
        super()._write_artifacts(run_dir, *args, **kwargs)
        if self.hk_capacity_execution == "partial":
            import json
            from pathlib import Path
            (Path(run_dir) / "artifacts/capacity_decisions.json").write_text(
                json.dumps(self._capacity_decisions, indent=2, allow_nan=False))

    def complete_open_allocation(self, wanted, fitted, available):
        """Spend feasible residual cash on existing long-only integer intents.

        This local extension uses the native order/margin/commission model;
        it does not delegate account execution to a research simulator.
        """
        if not self.us_complete_buy_allocation:
            return fitted
        if any(o.direction != 1 or o.leverage != 1 or o.size != int(o.size) for o in wanted):
            raise ValueError("US residual completion requires unlevered integer long orders")
        original = {o.symbol:o for o in wanted}
        current = {o.symbol:o for o in fitted}
        remaining = available - sum(o.cost for o in fitted)
        while True:
            candidates=[]
            for symbol, intent in original.items():
                previous=current.get(symbol)
                size=previous.size if previous else 0.0
                if size >= intent.size:
                    continue
                self._active_symbol=symbol
                next_order=replace(intent,size=size+1,
                    margin=self._calc_margin(symbol,size+1,intent.price,intent.leverage),
                    commission=self.calc_commission(size+1,intent.price,1,True))
                extra=next_order.cost-(previous.cost if previous else 0.0)
                if extra <= remaining:
                    gain=(2*(intent.size-size)-1)*intent.price**2
                    candidates.append((-gain,symbol,extra,next_order))
            if not candidates:
                break
            _,symbol,extra,next_order=min(candidates,key=lambda x:(x[0],x[1]))
            current[symbol]=next_order
            remaining-=extra
        if sum(o.cost for o in current.values()) > available+1e-9:
            raise RuntimeError("US residual allocation exceeds cash")
        return [current[s] for s in sorted(current)]

    def _hk_board_lot(self, symbol: str) -> int:
        """Return the board lot for one HK symbol.

        A symbol the configured table does not cover is sized on the default
        lot, which looks exactly like data in the output, so the miss is
        recorded and the run can state which lot sizes were assumed.

        Args:
            symbol: HK symbol of the order being sized.

        Returns:
            The configured board lot, or the default lot when none applies.
        """
        key = _hk_lot_key(symbol) if symbol else "<no active symbol>"
        lot = self.hk_lot_sizes.get(key, 0)
        if lot > 0:
            if self.hk_board_lot_reductions:
                from backtest.engines.hk_lot_reductions import resolve_lot
                return resolve_lot(symbol, lot, self.hk_board_lot_reductions, self._bar_ts)
            return lot
        if self.hk_require_explicit_lots:
            raise ValueError(f"missing explicit HK board lot: {symbol}")
        if key not in self.lot_assumptions:
            self.lot_assumptions[key] = _DEFAULT_HK_BOARD_LOT
            logger.warning(
                "HK symbol %r has no usable hk_lot_sizes entry; sizing it on "
                "the default %d-share lot (reported under lot_assumptions).",
                key,
                _DEFAULT_HK_BOARD_LOT,
            )
        return _DEFAULT_HK_BOARD_LOT

    def _engine_diagnostics(self) -> dict[str, Any]:
        """Report every HK symbol this run sized on the default board lot."""
        diagnostics = {
            "lot_assumptions": [
                {"symbol": symbol, "field": "board_lot", "value": lot}
                for symbol, lot in sorted(self.lot_assumptions.items())
            ]
        } if self.lot_assumptions else {}
        if self.hk_board_lot_reductions:
            diagnostics["hk_board_lot_reductions"] = self.hk_board_lot_reductions
        return diagnostics

    def round_size(self, raw_size: float, price: float) -> float:
        """US: fractional; HK: per-symbol board lots; Canada/UK: whole shares.

        HK sizing reads the lot of ``self._active_symbol``, which the base
        engine sets before every sizing call, so the signature stays the same
        across engines.

        TSX and TSXV accept odd and mixed lots through dedicated facilities,
        so forcing every order to a board lot would reject valid retail trades.
        Canada and UK exchanges have no native fractional-share order, hence
        the whole-share floor.
        """
        if self.market == "hk":
            lot = self._hk_board_lot(self._active_symbol)
            return max(int(raw_size / lot) * lot, 0)
        if self.market in {"ca", "uk"} or (self.market == "us" and self.us_whole_shares):
            return float(math.floor(max(raw_size, 0.0)))
        return round(max(raw_size, 0.0), 2)

    def calc_commission(self, size: float, price: float, direction: int, is_open: bool) -> float:
        """US: zero; HK: stamp tax + levies; Canada: configured broker rate;
        UK: SDRT on the buyer only.

        ``direction`` is the order/position side (1=buy-long/short-cover,
        -1=sell/short). Trade side is direction on opens and -direction on
        closes (closing a long sells; covering a short buys). UK SDRT applies
        to purchases of every kind: opening long and buying to cover.
        """
        if self.market == "hk":
            notional = size * price
            if self.hk_all_in_fee_bps is not None:
                return max(notional * self.hk_all_in_fee_bps / 10000, self.hk_minimum_fee) if size > 0 else 0.0
            comm = notional * self.hk_commission       # broker commission
            comm += notional * self.hk_stamp_tax       # stamp tax bilateral
            comm += notional * self.hk_levy            # SFC + FRC levies
            comm += notional * self.hk_settlement      # CCASS settlement
            return comm
        if self.market == "ca":
            return size * price * self.ca_commission
        if self.market == "uk":
            # SDRT is a purchase-side charge only: 0.5% of consideration on
            # the buyer, rounded to the nearest penny (FA86/S99(13); an exact
            # ½p rounds UP). Python's float round() is banker's rounding and
            # handles 1.005 inconsistently (-> 1.00), so use Decimal
            # ROUND_HALF_UP for the statutory direction.
            #
            # While open orders carry buyer/seller as the sign directly, a
            # CLOSE passes the *position* side: closing a long (direction=1)
            # is a sale, covering a short (direction=-1) is a purchase.
            trade_is_buy = direction > 0 if is_open else direction < 0
            if trade_is_buy:
                consideration = Decimal(str(size)) * Decimal(str(price))
                tax = consideration * Decimal(str(self.uk_stamp_tax))
                return float(tax.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            return 0.0
        # US defaults remain zero; explicit research/broker fee contracts can
        # include both a notional rate and a per-fill minimum. Zero quantity
        # is not a trade and must not incur the minimum charge.
        if self.market == "us" and size > 0:
            context = getattr(self, "_day_fee_context", None)
            if context is not None and is_open:
                reference = context["cost_reference_price"]
                return max(size * reference * self.us_commission, self.us_minimum_fee) + size * (reference - price)
            return max(size * price * self.us_commission, self.us_minimum_fee)
        return 0.0

    def apply_slippage(self, price: float, direction: int) -> float:
        """Apply market slippage and Canada's official price-increment grid."""
        if self.market == "hk":
            rate = self.slippage_hk
        elif self.market == "ca":
            rate = self.slippage_ca
        elif self.market == "uk":
            rate = self.slippage_uk
        else:
            rate = self.slippage_us
        slipped = price * (1 + direction * rate)
        if self.market != "ca":
            return slipped

        # TSX/TSXV standard increments: $0.005 below $0.50, otherwise $0.01.
        # Round against the trader: buys/cover orders up, sells/shorts down.
        tick = 0.005 if slipped < 0.50 else 0.01
        units = slipped / tick
        if direction > 0:
            steps = math.ceil(units - 1e-12)
        elif direction < 0:
            steps = math.floor(units + 1e-12)
        else:
            steps = round(units)
        return round(steps * tick, 3 if tick == 0.005 else 2)
