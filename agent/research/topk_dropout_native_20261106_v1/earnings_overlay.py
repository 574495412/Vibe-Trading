"""Map sealed quarterly disclosures to the common equity panel at the closing clock."""

import json

import exchange_calendars as xcals
import numpy as np
import pandas as pd


def earnings_inputs(folder, reference, sha):
    path = folder / "features.json"
    seal = folder / "input_completion.json"
    pinned = json.loads(seal.read_text())["files"][str(path)]
    assert sha(path) == pinned
    snapshots = json.loads(path.read_text())
    calendar = xcals.get_calendar("XNYS")
    values = pd.DataFrame(np.nan, index=reference.index, columns=reference.columns)
    sectors = pd.DataFrame(None, index=reference.index, columns=reference.columns, dtype=object)
    excluded_late = 0
    for day in reference.index:
        cutoff = calendar.session_close(day)
        seen = set()
        for record in snapshots[str(day.date())].values():
            symbols = record["symbols"]
            if len(symbols) != 1:
                continue
            symbol = f"{symbols[0]}.US"
            if symbol not in reference.columns or pd.isna(reference.at[day, symbol]):
                continue
            assert symbol not in seen, (day, symbol)
            seen.add(symbol)
            score = record.get("values", {}).get("EQ")
            if score is None:
                continue
            available = record.get("available_at")
            assert available is not None and record.get("accession")
            if pd.Timestamp(available) > cutoff:
                excluded_late += 1
                continue
            values.at[day, symbol] = float(score)
            sectors.at[day, symbol] = record.get("sector")
    return values, sectors, {str(path): pinned, str(seal): sha(seal)}, excluded_late
