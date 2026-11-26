"""Record regular-session signal deadlines for the isolated forward pair."""

from datetime import datetime, timezone

import exchange_calendars as xcals
import pandas as pd

from run_native import HERE, read, save, sha

MARKET_CALENDAR_URL = "https://www.nyse.com/trade/hours-calendars"


def decision_windows(start, last_decision):
    start = pd.Timestamp(start)
    last_decision = pd.Timestamp(last_decision)
    schedule = xcals.get_calendar("XNYS", start=start, end=last_decision + pd.Timedelta(days=10)).schedule
    sessions = schedule.index
    return {
        signal.date().isoformat(): {
            "decision_close_utc": schedule.at[signal, "close"].isoformat(),
            "execution_session": execution.date().isoformat(),
            "execution_open_utc": schedule.at[execution, "open"].isoformat(),
        }
        for signal, execution in zip(sessions[:-1], sessions[1:], strict=True)
        if signal <= last_decision and signal.month != execution.month
    }


def verify_sealing_window(window, observed_at, input_captured_times):
    """All required inputs must be present before the account records a decision."""
    observed = pd.Timestamp(observed_at)
    close = pd.Timestamp(window["decision_close_utc"])
    opening = pd.Timestamp(window["execution_open_utc"])
    if observed.tzinfo is None or not close <= observed < opening:
        raise ValueError("decision is outside the close-to-next-open sealing window")
    captures = tuple(pd.Timestamp(value) for value in input_captured_times)
    if not captures or any(pd.isna(ts) or ts.tzinfo is None or ts > observed for ts in captures):
        raise ValueError("required evidence has no valid captured-at clock before the decision")


def main():
    root = HERE / "runtime/paper_filing_forward_v1"
    candidate, control = (read(root / name) for name in ("profile.json", "control_profile.json"))
    if candidate["start_on"] != control["start_on"] or candidate["account_id"] != control["paired_candidate_id"]:
        raise ValueError("mismatched forward account pair")
    start = pd.Timestamp(candidate["start_on"])
    last_decision = start + pd.offsets.MonthEnd(12)
    output = root / "calendar.json"
    if output.exists():
        raise FileExistsError(output)
    save(
        output,
        {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "calendar": "XNYS",
            "calendar_source": MARKET_CALENDAR_URL,
            "exchange_calendars_version": xcals.__version__,
            "protocol_sha256": sha(HERE / "protocol_filing_forward.md"),
            "candidate_profile_sha256": sha(root / "profile.json"),
            "control_profile_sha256": sha(root / "control_profile.json"),
            "start_on": candidate["start_on"],
            "windows": decision_windows(start, last_decision),
        },
    )


if __name__ == "__main__":
    main()
