"""Supervised, broker-authenticated ETF paper service.

Execution requires an explicit local release plus a reconciled broker-paper
round trip. Broker balances are not the isolated strategy performance ledger.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time
from urllib.parse import urlsplit

SYMBOLS = ("MTUM.US", "QUAL.US")
CAPITAL = Decimal("10000")


def stamp():
    return datetime.now(timezone.utc).isoformat()


def save(path, payload):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(payload, out, ensure_ascii=False, indent=2)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    temporary.replace(path)


def private_values(path, names):
    """Read exactly the allowed fields; never export/source the copied env file."""
    from dotenv import dotenv_values

    path = Path(path)
    mode = path.lstat()
    if not stat.S_ISREG(mode.st_mode) or mode.st_uid != os.getuid() or mode.st_mode & 0o077:
        raise PermissionError("credential_file_permissions")
    values = dotenv_values(path, interpolate=False)
    result = {name: str(values.get(name) or "").strip() for name in names}
    if not all(result.values()):
        raise ValueError("missing_private_fields")
    return result


def paper_config(openapi, values):
    # Fail closed on older SDKs; no fallback to the default unrestricted mode.
    return openapi.Config.from_apikey(
        app_key=values["LONGBRIDGE_APP_KEY"],
        app_secret=values["LONGBRIDGE_APP_SECRET"],
        access_token=values["LONGBRIDGE_ACCESS_TOKEN"],
        enable_papertrading=True,
        enable_print_quote_packages=False,
        http_url="https://openapi.longbridge.com",
        trade_ws_url="wss://openapi-trade.longbridge.com/v2",
        quote_ws_url="wss://openapi-quote.longbridge.com/v2",
    )


def safe_error(error):
    code = getattr(error, "code", None)
    codes = [str(code)] if isinstance(code, int) else re.findall(r"(?:code|Code)[\s:=\(]+([0-9]{3,})", str(error))
    return {"error_type": type(error).__name__, "error_codes": codes}


def readiness(cash, positions, orders, estimates):
    # Converted total_cash / net_assets and margin_max_qty cannot fund this cash strategy.
    usd = sum((Decimal(i["available_cash"]) for i in cash if i["currency"] == "USD"), Decimal(0))
    if any(Decimal(i["available_cash"]) < 0 for i in cash):
        state = "BORROWED_CURRENCY_REQUIRES_REVIEW"
    elif any(p["symbol"] in SYMBOLS and Decimal(p["quantity"]) != 0 for p in positions):
        state = "STRATEGY_SYMBOL_POSITION_REQUIRES_RECONCILIATION"
    elif any(o["symbol"] in SYMBOLS and o["status"].split(".")[-1] not in {"Filled", "Canceled", "Rejected", "Expired", "PartialWithdrawal"} for o in orders):
        state = "STRATEGY_SYMBOL_OPEN_ORDER_REQUIRES_RECONCILIATION"
    elif usd < CAPITAL or any(Decimal(estimates[s]["cash_max_qty"]) < 1 for s in SYMBOLS):
        state = "WAIT_USD_CASH"
    else:
        state = "FUNDED_EXECUTION_VALIDATION_PENDING"
    return state, str(usd)


def probe(credentials, root=None):
    from longbridge import openapi

    result = {"checked_at_utc": stamp(), "broker_authenticated": False,
              "paper_environment_verified": False, "server_paper_guard_enabled": True,
              "state": "CONNECTION_BLOCKED", "orders_enabled": False,
              "real_orders_enabled": False, "orders_submitted_by_service": 0,
              "strategy_capital_usd": str(CAPITAL),
              "strategy": {"MTUM.US": "0.5", "QUAL.US": "0.5"},
              "first_decision_session": "2026-11-30",
              "first_execution_session": "2026-12-01",
              "execution_validation": "NOT_COMPLETED", "strategy_return": None}
    try:
        values = private_values(credentials, ("LONGBRIDGE_APP_KEY", "LONGBRIDGE_APP_SECRET", "LONGBRIDGE_ACCESS_TOKEN"))
        cfg = paper_config(openapi, values)
        trade = openapi.TradeContext(cfg)
        balances = trade.account_balance(currency="USD")
        result.update(broker_authenticated=True, paper_environment_verified=True)
        cash = [{"currency": i.currency, "available_cash": str(i.available_cash),
                 "settling_cash": str(i.settling_cash), "frozen_cash": str(i.frozen_cash)}
                for a in balances for i in a.cash_infos]
        positions = [{"symbol": p.symbol, "quantity": str(p.quantity), "available_quantity": str(p.available_quantity)}
                     for ch in trade.stock_positions().channels for p in ch.positions]
        orders = [{"order_id": o.order_id, "symbol": o.symbol, "status": str(o.status)} for o in trade.today_orders()]
        result.update(cash_by_currency=cash, existing_positions=positions,
                      broker_orders=orders, today_orders_count=len(orders), today_executions_count=len(trade.today_executions()))
        quote = openapi.QuoteContext(cfg)
        quotes = quote.quote(list(SYMBOLS))
        prices = {q.symbol: q.last_done for q in quotes}
        if set(prices) != set(SYMBOLS) or any(p <= 0 for p in prices.values()):
            raise ValueError("incomplete_quotes")
        estimates = {}
        for symbol in SYMBOLS:
            q = trade.estimate_max_purchase_quantity(symbol=symbol, order_type=openapi.OrderType.LO,
                  side=openapi.OrderSide.Buy, price=prices[symbol], currency="USD")
            estimates[symbol] = {"cash_max_qty": str(q.cash_max_qty), "margin_max_qty": str(q.margin_max_qty)}
        state, usd_cash = readiness(cash, positions, orders, estimates)
        result.update(state=state, usd_available_cash=usd_cash, broker_buy_limits=estimates,
                      indicative_prices={s: str(p) for s, p in prices.items()},
                      quotes_received_at_utc=stamp())
        release = Path(root) / "execution_release.json" if root else None
        if release and release.exists():
            settings = json.loads(release.read_text())
            if settings.get("paper_execution_enabled") is True:
                if settings.get("capital_usd") != "10000" or settings.get("cross_currency_paper_buying_power_authorized") is not True:
                    raise ValueError("invalid_execution_release")
                for filename, expected in settings["source_hashes"].items():
                    if hashlib.sha256(Path(filename).read_bytes()).hexdigest() != expected:
                        raise ValueError("execution_source_changed")
                result['first_decision_session'] = settings.get('first_decision_session', result['first_decision_session'])
                result['first_execution_session'] = settings.get('first_execution_session', result['first_execution_session'])
                from .longbridge_etf_paper import strategy_step
                result.update(strategy_step(credentials, root, result))
    except Exception as error:
        result.update(state="CONNECTION_OR_EXECUTION_REVIEW_REQUIRED", orders_enabled=False, execution_active=False, **safe_error(error))
    return result


def notify(root, notification_env, result):
    """Notify on state transitions; retry failures without logging secret URLs."""
    import requests

    path = root / "notification_state.json"
    previous = json.loads(path.read_text()) if path.exists() else {}
    key = hashlib.sha256(json.dumps([result["state"], result.get("error_codes"), result["strategy_capital_usd"],
          result.get("strategy_orders"), result.get("strategy_fill_quantity"), result.get("drawdown35_alert")]).encode()).hexdigest()
    if previous.get("delivered_key") == key:
        return {"delivery_accepted": True, "deduplicated": True}
    try:
        url = private_values(notification_env, ("WECHAT_WORK_WEBHOOK",))["WECHAT_WORK_WEBHOOK"]
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "qyapi.weixin.qq.com" or parsed.path != "/cgi-bin/webhook/send":
            raise ValueError("unexpected_notification_destination")
        labels = {
            "WAIT_USD_CASH": "等待美元虚拟现金；融资买入关闭",
            "FUNDED_EXECUTION_VALIDATION_PENDING": "美元资金已就绪；待完成模拟成交及重启对账验证",
            "BORROWED_CURRENCY_REQUIRES_REVIEW": "检测到负币种现金，等待核对",
            "WAIT_MONTH_END": "服务运行中，等待下次月末调仓信号",
            "INITIAL_TARGET_READY_WAIT_OPEN": "首次建仓目标已保存，等待最近交易日开盘执行",
            "TARGET_READY_WAIT_NEXT_OPEN": "月末目标已记录，等待下一交易日开盘",
            "EXECUTING_MONTHLY_TARGET": "正在执行月度模拟调仓",
        }
        body = ("Vibe-Trading 本地长桥模拟服务\n"
                "策略：QUAL / MTUM 各50%，独立额度10,000美元\n"
                + "状态：" + labels.get(result["state"], result["state"]) + "\n"
                + "账户认证：" + ("已通过模拟环境校验" if result.get("paper_environment_verified") else "未通过") + "\n"
                + "当前可用美元：" + result.get("usd_available_cash", "未知") + "\n"
                + ("模拟执行已启用；允许港币抵押的模拟购买力，独立策略额度10,000美元。\n"
                   + "策略订单数：" + str(result.get("strategy_orders", 0))
                   + "；策略累计成交股数：" + str(result.get("strategy_fill_quantity", 0))
                   if result.get("execution_active") else "交易执行暂停，等待检查通过。"))
        response = requests.post(url, json={"msgtype": "text", "text": {"content": body}}, timeout=12, allow_redirects=False)
        code = response.json().get("errcode")
        receipt = {"http_status": response.status_code, "errcode": code,
                   "delivery_accepted": response.status_code == 200 and code == 0}
    except Exception as error:
        receipt = {"delivery_accepted": False, "error_type": type(error).__name__}
    previous.update(last_attempt_at_utc=stamp(), last_receipt=receipt)
    if receipt["delivery_accepted"]:
        previous["delivered_key"] = key
    save(path, previous)
    return receipt


def cycle(root, credentials, notification_env):
    # Keep native SDK contexts in bounded subprocesses (macOS teardown issue).
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LONGBRIDGE_", "LONGPORT_"))}
    argv = [sys.executable, "-m", "src.trading.longbridge_paper_runtime", "--worker", "--credentials", str(credentials), "--root", str(root)]
    try:
        process = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=75)
        if process.returncode:
            raise RuntimeError("worker_failed")
        result = json.loads(process.stdout)
    except Exception as error:
        result = {"state": "WORKER_FAILED", "checked_at_utc": stamp(), "strategy_capital_usd": str(CAPITAL),
                  "orders_enabled": False, "real_orders_enabled": False, **safe_error(error)}
    result.update(service_pid=os.getpid(), service_started_at_utc=SERVICE_STARTED,
                  service_mode="BROKER_PAPER_ETF",
                  source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    result["notification"] = notify(root, notification_env, result)
    save(root / "status.json", result)
    return result


SERVICE_STARTED = stamp()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", required=True, type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--notification-env", type=Path)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(probe(args.credentials, args.root)), flush=True)
        os._exit(0)
    if not args.root or not args.notification_env:
        parser.error("--root and --notification-env are required")
    args.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.root.chmod(0o700)
    with (args.root / "service.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stopping = False

        def stop(signum, frame):
            nonlocal stopping
            stopping = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        while not stopping:
            result = cycle(args.root, args.credentials, args.notification_env)
            print(json.dumps({k: result.get(k) for k in ("checked_at_utc", "state", "service_pid", "execution_active")}), flush=True)
            if args.once:
                break
            for _ in range(60):
                if stopping:
                    break
                time.sleep(1)
        save(args.root / "stopped.json", {"at_utc": stamp(), "pid": os.getpid()})


if __name__ == "__main__":
    main()
