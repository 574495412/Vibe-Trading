"""Read-only, redacted broker-paper status for the existing Web surface."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess

from src.config.paths import get_runtime_root


def _process_matches(pid: int, root: Path) -> bool:
    if pid <= 0:
        return False
    try:
        reply = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=2)
        return reply.returncode == 0 and "src.trading.longbridge_paper_runtime" in reply.stdout and str(root) in reply.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


def _number(value):
    try:
        parsed = Decimal(str(value))
        return str(parsed) if parsed.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def list_paper_services(root: Path | None = None, *, now=None, process_matches=_process_matches):
    """Expose strategy-only fields; never read credentials or broker account NAV."""
    root = root or get_runtime_root()
    now = now or datetime.now(timezone.utc)
    result = []
    for directory in sorted(root.glob("longbridge-paper-*"))[:20]:
        if directory.is_symlink() or not re.fullmatch(r"longbridge-paper-[0-9]+", directory.name):
            continue
        path = directory / "status.json"
        if not path.is_file() or path.is_symlink():
            continue
        base = {"id": directory.name, "label": "Longbridge · QUAL / MTUM", "alive": False,
                "execution_enabled": False, "broker_verified": False, "phase": "STATUS_UNAVAILABLE",
                "capital_usd": None, "checked_at_utc": None, "strategy_orders": 0,
                "strategy_fill_quantity": "0", "first_execution_session": None, "positions": {},
                "notification_accepted": False}
        try:
            if path.stat().st_size > 100000:
                raise ValueError("oversized_status")
            payload = json.loads(path.read_text())
            checked = datetime.fromisoformat(payload["checked_at_utc"])
            age = (now - checked).total_seconds()
            fresh = 0 <= age <= 180
            alive = fresh and process_matches(int(payload["service_pid"]), directory)
            phase = payload.get("state", "UNKNOWN")
            if not isinstance(phase, str) or not re.fullmatch(r"[A-Z0-9_]{1,100}", phase):
                phase = "UNKNOWN"
            base.update(alive=alive, phase=phase if alive else "STOPPED_OR_STALE",
                execution_enabled=alive and payload.get("orders_enabled") is True and payload.get("real_orders_enabled") is False,
                broker_verified=alive and payload.get("paper_environment_verified") is True,
                checked_at_utc=checked.isoformat(), capital_usd=_number(payload.get("strategy_capital_usd")),
                strategy_orders=max(0,int(payload.get("strategy_orders",0))),
                strategy_fill_quantity=_number(payload.get("strategy_fill_quantity","0")),
                positions={s:_number(q) for s,q in payload.get("strategy_positions",{}).items() if s in {"QUAL.US","MTUM.US"}},
                notification_accepted=payload.get("notification",{}).get("delivery_accepted") is True)
            day = payload.get("first_execution_session")
            if isinstance(day,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",day):
                base["first_execution_session"] = day
        except (ValueError, TypeError, KeyError, OSError, OverflowError, AttributeError):
            pass
        result.append(base)
    return result
