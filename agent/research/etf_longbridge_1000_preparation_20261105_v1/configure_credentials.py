"""User-operated hidden prompts; save secrets only to the existing OS vault."""
from getpass import getpass

from .preflight import CONNECTION_ID, PROFILE_ID


def main():
    from src.trading.connections import ConnectionStore
    store = ConnectionStore()
    connection = store.get(CONNECTION_ID)
    if connection.profile_id != PROFILE_ID:
        raise ValueError('Unexpected connection profile')
    values = {name: getpass('Longbridge ' + name + ' (hidden): ').strip()
              for name in ['app_key', 'app_secret', 'access_token']}
    if not all(values.values()):
        raise ValueError('All three credential fields are required; nothing saved')
    store.credentials.save(CONNECTION_ID, values)
    print('Credentials saved to the OS vault for the read-only connection. No broker order was sent.')


if __name__ == '__main__':
    main()
