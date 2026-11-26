"""CSV epoch preparation only; preserve price strings, never simulate a book."""
import re
from collections import OrderedDict


def indexed(rows):
    out=OrderedDict()
    for row in rows:
        day=row['date']
        if not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) or day in out:
            raise ValueError('Unique ISO daily source labels required')
        out[day]=dict(row)
    if list(out)!=sorted(out):raise ValueError('Source rows must be chronological')
    return out


def splice_rows(early,late,*,cutover,start,end,scores,decisions,symbol):
    """Both epochs: earlier before cutover, later from cutover; no fill.

    Single-source assets retain only their actual existing rows. Supplying a
    score cannot create a missing price bar or backfill an IPO history.
    """
    a=indexed(early) if early is not None else None
    b=indexed(late) if late is not None else None
    if a is not None and b is not None:
        selected={d:r for d,r in a.items() if d<cutover}
        selected.update({d:r for d,r in b.items() if d>=cutover})
    else:selected=a if a is not None else b
    if selected is None:raise ValueError('At least one source required')
    output=[]
    for day,row in sorted(selected.items()):
        if not start<=day<=end:continue
        new=dict(row)
        new['decision_monthly']='1' if day in decisions else '0'
        new['score_monthly_full']=scores.get(day,'') if day in decisions else ''
        new['score_monthly_benchmark']='1' if symbol=='SPY.US' and day in decisions else ''
        output.append(new)
    return output
