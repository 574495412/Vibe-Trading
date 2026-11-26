"""Positive abnormal volume for a separately admitted SEC event window."""
import numpy as np

__alpha_meta__ = {
    "id": "core_earnings_event_volume",
    "nickname": "SEC业绩类别公告异常成交量",
    "theme": ["volume"],
    "formula_latex": r"\overline{VOL}_{[-1,+1]}/\overline{VOL}_{[-63,-8]}-1",
    "columns_required": ["close"],
    "extras_required": ["event_share_volume_mean", "reference_share_volume_mean"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 21,
    "stage": "research",
    "notes": "LLM2008 eq4 positive direction; local SEC2.02 date, fixed cohort and monthly evaluation adapt the source Compustat event date/CRSP sample. Native reader must admit 3 event and 56 reference session means, completed clocks and unit-event exclusions. Not earnings surprise, media sentiment, or independent event-class alpha; current-vintage inputs do not certify historical first-seen.",
}


def compute(panel):
    event = panel['event_share_volume_mean']
    reference = panel['reference_share_volume_mean']
    valid = np.isfinite(event) & event.ge(0) & np.isfinite(reference) & reference.gt(0)
    return event.div(reference).sub(1).where(valid).replace([np.inf, -np.inf], np.nan)
