"""Freeze potential source conflicts using only notice/session clocks.

Includes every frozen notification, irrespective of prices, fills, cash,
positions or returns. This queue is not a semantic exclusion or new signal.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import pandas as pd
from src.quantlib.repurchase_calendar import notice_deadline

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    output = HERE / 'potential_source_review_frontier.json'
    assert not output.exists()
    context = json.loads((HERE / 'context.json').read_text())
    days = list(context['decision_closes'])
    closes = pd.DatetimeIndex(context['decision_closes'].values())
    queue = {}
    for day, notices in context['notices'].items():
        at = days.index(day)
        end = min(int(closes.searchsorted(notice_deadline(closes[at]))), len(days)-1)
        for notice in notices:
            for candidate_day in days[at:end+1]:
                for update in context['uncertainty'].get(candidate_day, []):
                    if update['symbol'] != notice['symbol']:
                        continue
                    row = queue.setdefault(update['source_id'], dict(
                        source_id=update['source_id'], symbol=update['symbol'],
                        reason=update['reason'], observed_day=candidate_day,
                        related_notifications=[]))
                    row['related_notifications'].append(notice['notification_id'])
    rows = sorted(queue.values(), key=lambda r: (r['observed_day'], r['source_id']))
    assert len(rows) == 10
    value = dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_any_new_semantic_review=True,
        context_sha256=sha(HERE / 'context.json'),
        method='All250 frozen notices;source uncertainty on same issuer from notice close through first eligible close at/after3localcalendar-day deadline. No price/position/cash/return selection.',
        meaning='Potential same-day entry blockers or held-source conflicts;not proof of actual holdings or semantic labels.',
        full_input_sources=6229, positive_notifications=250, queue=rows,
        queued_sources=10, ready_unreviewed_or_unresolved=9, unknown_capture=1,
        complete_news_coverage=False, new_semantic_reviews=0,
        new_accounts=0, goal_complete=False)
    output.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n')
    print('FROZEN 10 potential source conflicts;no prices/fills/returns;no semantic labels')


if __name__ == '__main__':
    main()
