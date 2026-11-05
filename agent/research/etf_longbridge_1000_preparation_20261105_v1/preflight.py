"""Longbridge connection diagnostics; no order, cancel or live-runner method."""
from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONNECTION_ID = 'etf-quality-momentum-longbridge-readonly'
PROFILE_ID = 'longbridge-live-sdk-readonly'


def probe():
    from src.config.paths import get_runtime_root
    from src.trading.profiles import profile_by_id
    from src.trading.service import _sdk_config, _sdk_module

    profile = profile_by_id(PROFILE_ID)
    assert profile.readonly and 'orders.place' not in profile.capabilities
    module = _sdk_module(profile.connector)
    config = _sdk_config(profile, module, {'connection_id': CONNECTION_ID})
    status = module.check_status(config)
    result = {'checked_at_utc': datetime.now(timezone.utc).isoformat(),
              'broker': 'longbridge', 'connection_id': CONNECTION_ID, 'profile_id': PROFILE_ID,
              'runtime_root': str(get_runtime_root()), 'sdk_version': version('longbridge'),
              'funding_limit_USD': 1000,
              'credential_fields_present': {k: bool(getattr(config, k)) for k in ['app_key', 'app_secret', 'access_token']},
              'status': status['connection_state'], 'error_code': status['error_code'],
              'credential_source': status['credential_source'], 'sdk_installed': status['sdk']['installed'],
              'authenticated_read_only': status['connection_state'] == 'connected' and status['status'] == 'ok',
              'broker_account_environment_verified': False, 'live_order_transport_supported': False,
              'actual_fee_schedule_verified': False, 'actual_settled_cash_verified': False,
              'orders_submitted': 0, 'orders_canceled': 0, 'orders_enabled': False,
              'live_runner_started': False, 'ready_for_unattended_live_trading': False,
              'environment_note': 'The selected profile is operator-declared live-readonly; token environment is not independently established by this local profile.'}
    if result['authenticated_read_only']:
        payload = module.get_account_and_positions(config)
        orders = module.get_open_orders(config, include_executions=True)
        result.update(account_and_positions_read=True,
                      balance_currencies=[r.get('currency') for r in payload['account']['balances']],
                      position_count=len(payload['positions']['positions']),
                      open_order_count=len(orders.get('orders', [])),
                      execution_count=len(orders.get('executions', [])))
    return result


def main():
    try:
        result = probe()
    except Exception as error:
        # Broker and vault exceptions can contain secrets; emit only the class.
        result = {'checked_at_utc': datetime.now(timezone.utc).isoformat(),
                  'status': 'preflight_error', 'error_type': type(error).__name__,
                  'orders_enabled': False, 'orders_submitted': 0, 'orders_canceled': 0,
                  'ready_for_unattended_live_trading': False}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    directory = HERE / 'preflight_receipts'; directory.mkdir(exist_ok=True)
    with (directory / (stamp + '.json')).open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result), flush=True)
    # The SDK's native context destruction can abort on macOS. This is a
    # dedicated read-only probe process; all output has already been flushed.
    os._exit(0 if result['status'] != 'preflight_error' else 1)


if __name__ == '__main__':
    main()
