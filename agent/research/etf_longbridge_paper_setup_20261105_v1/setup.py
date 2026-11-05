"""Local-only paper credential entry and optional read-only account check."""
import argparse
from getpass import getpass
import json
import os
import sys

CONNECTION_ID = 'etf-quality-momentum-longbridge-paper'
PROFILE_ID = 'longbridge-paper-sdk'
FIELDS = ('app_key', 'app_secret', 'access_token')


def ensure_connection(store):
    connection = store.ensure(CONNECTION_ID, PROFILE_ID, 'QUAL/MTUM · USD1000 · 长桥模拟账户')
    if connection.profile_id != PROFILE_ID:
        raise ValueError('Unexpected paper connection profile')
    return connection


def configure(store, prompt=getpass):
    ensure_connection(store)
    values = {name: prompt('模拟账户 ' + name + '（输入隐藏）: ').strip() for name in FIELDS}
    if not all(values.values()):
        raise ValueError('三项凭据都需要填写；本次没有保存')
    store.credentials.save(CONNECTION_ID, values)
    return {'status': 'paper_credentials_saved_to_OS_vault', 'connection_id': CONNECTION_ID,
            'orders_enabled': False, 'network_requests_made': False}


def scoped_config(store):
    ensure_connection(store)
    values = store.credentials.load(CONNECTION_ID, FIELDS)
    missing = [name for name in FIELDS if not str(values.get(name, '')).strip()]
    if missing:
        # Never fall back to legacy/global credentials: those could be live.
        return None, missing
    from src.trading.connectors.longbridge.sdk import LongbridgeConfig
    return LongbridgeConfig.from_mapping({**{name: values[name] for name in FIELDS},
        'profile': 'paper', 'region': 'global', 'readonly': True}), []


def check(store):
    config, missing = scoped_config(store)
    if missing:
        return {'status': 'paper_credentials_missing', 'missing_fields': missing,
                'orders_enabled': False, 'network_requests_made': False}
    from src.trading.connectors.longbridge.sdk import check_status
    result = check_status(config)
    return {'status': result['connection_state'], 'error_code': result['error_code'],
            'connection_id': CONNECTION_ID, 'profile_id': PROFILE_ID,
            'credential_source': 'paper_connection_OS_vault_only',
            'paper_environment': 'user-declared by choosing the paper Access Token',
            'account_environment_independently_verified': False, 'orders_enabled': False,
            'authenticated_read_only': result['status'] == 'ok' and result['connection_state'] == 'connected'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--prepare', action='store_true')
    group.add_argument('--check', action='store_true')
    args = parser.parse_args()
    try:
        from src.trading.connections import ConnectionStore
        store = ConnectionStore()
        if args.prepare:
            ensure_connection(store)
            result = {'status': 'paper_connection_prepared', 'connection_id': CONNECTION_ID,
                      'profile_id': PROFILE_ID, 'credentials_written': False, 'orders_enabled': False}
        elif args.check:
            result = check(store)
        else:
            if not sys.stdin.isatty():
                raise RuntimeError('请在本机交互式终端运行，凭据不得通过管道输入')
            print('请填写长桥开发者中心的模拟账户凭据。不会下单，也不会修改实盘连接。')
            result = configure(store)
            print('已存入本机钥匙串。回到聊天回复“已配置模拟账号”即可。')
        print(json.dumps(result, ensure_ascii=False), flush=True)
        code = 0
    except KeyboardInterrupt:
        print('已取消。', flush=True); code = 130
    except Exception as error:
        # Do not print native SDK/keyring exception text, which can carry secrets.
        print(json.dumps({'status': 'setup_failed', 'error_type': type(error).__name__,
                          'orders_enabled': False}), flush=True)
        code = 1
    # A native Longbridge context can abort during macOS teardown.
    os._exit(code)


if __name__ == '__main__':
    main()
