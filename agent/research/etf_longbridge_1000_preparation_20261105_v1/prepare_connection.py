"""Create credential-free read-only metadata and a non-executable budget draft."""
from datetime import datetime, timezone
import json
from pathlib import Path

from .preflight import HERE, CONNECTION_ID, PROFILE_ID
from src.trading.connections import ConnectionStore
from src.trading.profiles import profile_by_id


def main():
    profile = profile_by_id(PROFILE_ID)
    assert profile.readonly and 'orders.place' not in profile.capabilities
    store = ConnectionStore()
    before = store.path.read_text() if store.path.exists() else None
    connection = store.ensure(CONNECTION_ID, PROFILE_ID, 'QUAL/MTUM · USD1000 · 长桥只读核验')
    draft = {
        'prepared_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'CONFIGURATION_PREPARED_AUTHENTICATION_AND_LIVE_TRANSPORT_UNAVAILABLE',
        'user_broker_and_budget': '长桥 1000', 'currency': 'USD', 'initial_strategy_capital': '1000',
        'maximum_external_funding_including_costs': '1000', 'borrowing_permitted': False,
        'budget_interpretation_for_review': '1000USD initial allocation and external funding ceiling; isolated strategy profits remain invested under the original equity-based monthly weights. Market value may exceed1000USD after gains; no unrelated account cash may be added. This is an unactivated draft, not an ongoing1000USD mark-to-market hard cap.',
        'connection_id': connection.id, 'profile_id': profile.id, 'account_ref': None,
        'weights': {'QUAL.US': '.5', 'MTUM.US': '.5'},
        'nominal_target_USD_before_rounding_and_costs': {'QUAL.US': '500', 'MTUM.US': '500'},
        'share_unit': 'whole shares; actual targets rounded down, buys further reduced to preserve the cash/cost ceiling',
        'unallocated_cash': 'retained; not leveraged or replaced by another security',
        'existing_positions': 'unmanaged until explicitly assigned; do not sell unrelated holdings',
        'decision': 'Unchanged XNYS month-end completed close, first scheduled2026-11-30',
        'execution_window': 'Next regular session open, first scheduled2026-12-01; no retrospective or immediate initial trade',
        'first_decision_Asia_Shanghai': '2026-12-01 after05:00+08:00',
        'first_execution_Asia_Shanghai': '2026-12-01T22:30:00+08:00',
        'current_order_quantities': None, 'current_order_prices': None,
        'why_no_current_order': 'Future decision quotes, authenticated available cash, holdings, open orders and account-specific fees are not yet established.',
        'broker_fee_schedule': None, 'modeled_cost_reference': 'Research30bp+10bp slip with1USDminimum, double stress; not a Longbridge tariff.',
        'historical_drawdown_limit': '.35', 'future_loss_guaranteed': False,
        'automatic_risk_overlay_added': False,
        'source_candidate': 'etf_return_priority_validation_20261105_v1/quality_momentum',
        'read_only_checks_available': True, 'live_order_transport_supported_by_selected_profile': False,
        'orders_enabled': False, 'live_runner_started': False, 'broker_authenticated': False,
        'actual_trading_operation': 'User-operated brokerage action; this draft neither enables nor submits real trades.',
        'credential_setup': 'Use the local Vibe connection editor/OS credential vault for app_key, app_secret and access_token. No secrets in this draft, repository, or chat.',
        'account_data_center': 'unverified; generic balance/position APIs are forAP(HK/SG), US-DC needsUS-specific APIs. Host routingglobal/cn is not the account data center.',
    }
    for filename, value in [('connection_preparation_receipt.json', {
            'prepared_at_utc': draft['prepared_at_utc'], 'connection_id': connection.id,
            'profile_id': profile.id, 'metadata_path': str(store.path),
            'registry_previously_present': before is not None, 'broker_credentials_written': False,
            'selected_default_profile_changed': False, 'live_mandate_created': False}),
            ('deployment_draft.json', draft)]:
        with (HERE / filename).open('x') as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
    print({'connection': connection.id, 'capital_limit_USD': 1000, 'readonly': True, 'orders_enabled': False})


if __name__ == '__main__':
    main()
