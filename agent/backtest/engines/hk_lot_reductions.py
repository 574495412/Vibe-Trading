"""Opt-in sourced board-lot reductions; no share conversion or cash event."""
from datetime import date,datetime,time
from pathlib import Path
from zoneinfo import ZoneInfo
import hashlib


def canonical(symbol):
    head,sep,tail=str(symbol).strip().upper().partition('.')
    if sep!='.' or tail!='HK' or not head.isdigit():
        raise ValueError('HK lot reduction requires an HK symbol')
    return head.lstrip('0').zfill(4)+'.HK'


def validate_reductions(events,initial_lots,*,enabled):
    if not isinstance(events,list):raise ValueError('hk_board_lot_reductions must be a list')
    if not events:return []
    if not enabled:raise ValueError('HK lot reductions require explicit-lot HK daily cash rebalance')
    prior=dict(initial_lots);last={};out=[]
    for row in events:
        if not isinstance(row,dict):raise ValueError('HK lot reduction must be a mapping')
        symbol=canonical(row.get('symbol',''))
        before,after=row.get('old_lot'),row.get('new_lot')
        if any(isinstance(v,bool) or not isinstance(v,int) or v<=0 for v in [before,after]):
            raise ValueError('HK lot sizes require positive integers')
        if before!=prior.get(symbol) or not after<before or before%after:
            raise ValueError('HK lot reduction must divide the previous explicit lot')
        try:
            effective=date.fromisoformat(row['effective_date'])
            known=datetime.fromisoformat(row['known_at'].replace('Z','+00:00'))
        except (KeyError,ValueError,AttributeError,TypeError) as exc:
            raise ValueError('HK lot reduction requires ISO dates and a known-at clock') from exc
        if effective.isoformat()!=row['effective_date'] or effective<=last.get(symbol,date.min):
            raise ValueError('HK lot reductions must be strictly ordered and unique')
        if known.tzinfo is None or known>datetime.combine(effective,time(9,30),ZoneInfo('Asia/Hong_Kong')):
            raise ValueError('HK lot reduction is not known by the effective session open')
        if row.get('shares_unchanged') is not True or any(k in row for k in ['split_ratio','cash','amount']):
            raise ValueError('A board-lot change cannot convert shares or credit cash')
        if not row.get('source') or not row.get('source_file') or not row.get('source_sha256'):
            raise ValueError('HK lot reduction requires actual source bytes')
        path=Path(row['source_file'])
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=row['source_sha256']:
            raise ValueError('HK lot reduction source bytes mismatch')
        out.append({**row,'symbol':symbol});prior[symbol]=after;last[symbol]=effective
    return out


def resolve_lot(symbol,initial,events,timestamp):
    if not events:return initial
    key=canonical(symbol);relevant=[e for e in events if e['symbol']==key]
    if not relevant:return initial
    if timestamp is None:raise ValueError('Dated HK lot sizing requires an execution session')
    day=timestamp.date().isoformat();lot=initial
    for event in relevant:
        if event['effective_date']<=day:lot=event['new_lot']
    return lot
