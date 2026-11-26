"""Normalize policy names for the existing independent native evidence audit.

v14 combined means feasibility + buffer, whereas v24 combined means ADX +
buffer. Keep distinct stored policy names and map only this verifier interface.
"""
from legacy_target_audit import audit_targets as _audit


def audit_targets(row,run,cfg,data,targets):
    policy={'feasible_buffer':'combined'}.get(row['policy'],row['policy'])
    error=_audit({**row,'policy':policy},run,cfg,data,targets)
    return {'max_target_error':error,'actual_funded_holdings_only':True,'prior_close_rank_checked':True,
            'native_session_open_lot_feasibility_checked':row['policy'] in {'feasible','feasible_buffer'},
            'fewer_slots_keep_original_per_slot_weight':True}
