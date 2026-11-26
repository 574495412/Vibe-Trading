"""Admit two original frozen tone inputs; factor arithmetic belongs to Registry."""
import pandas as pd

from backtest.loaders.earnings_text_panel import admit_event_tone


def admit_tone_change_inputs(current, current_inference, previous, previous_inference,
                             pairing, *, symbol, decision_at):
    unknown = dict(current_tone=None, previous_tone=None, reason=None,
                   quarterly_identity_certified=False, historical_first_seen_certified=False)
    if pairing["status"] != "paired":
        return dict(unknown, reason="sequence:" + pairing["reason"])
    predecessor = pairing["predecessor"]
    if previous is None:
        return dict(unknown, reason="no_prior_selected_same_symbol_event")
    if pd.Timestamp(previous["decision"]) > pd.Timestamp(current["decision"]):
        return dict(unknown, reason="predecessor_first_selected_in_future")
    cik = current["issuer_cik"].zfill(10)
    if (previous["issuer_cik"].zfill(10) != cik or predecessor["cik"] != cik
            or previous["accession"] != predecessor["accession"]
            or pd.Timestamp(previous["known_at"]) != pd.Timestamp(predecessor["known_at"])):
        raise ValueError("Exact admitted predecessor identity required")
    if (previous["accession"] == current["accession"]
            or pd.Timestamp(previous["known_at"]) >= pd.Timestamp(current["known_at"])):
        raise ValueError("Distinct strictly earlier predecessor required")
    left = admit_event_tone(current, current_inference, symbol=symbol, decision_at=decision_at)
    right = admit_event_tone(previous, previous_inference, symbol=symbol, decision_at=decision_at)
    if left["score"] is None or right["score"] is None:
        return dict(unknown, reason="current:" + str(left["reason"]) if left["score"] is None
                    else "predecessor:" + str(right["reason"]))
    return dict(unknown, current_tone=left["score"], previous_tone=right["score"], reason=None,
                current_accession=current["accession"], previous_accession=previous["accession"],
                current_known_at=current["known_at"], previous_known_at=previous["known_at"])
