"""Independent count-based percentile/selection verification, no formation import."""
import argparse,json,hashlib
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

HERE=Path(__file__).resolve().parent


def main(output):
    p=json.loads((HERE/'protocol.json').read_text());rows=json.loads((HERE/'formation/decisions.json').read_text())
    members=p['issuer_members'];sectors=p['issuer_sectors'];scalars=targets=0
    for day,r in rows.items():
        valid={c for c,v in r['issuer_states'].items() if not v['excluded'] and v['EQ'] is not None and v['M12'] is not None}
        counts=Counter(sectors[c] for c in valid); common={c for c in valid if counts[sectors[c]]>=10}
        assert sorted(common)==r['common']
        ranks={k:{} for k in ('EQ','M12')}
        for c in common:
            group=[x for x in common if sectors[x]==sectors[c]]
            for k in ranks:
                value=D(str(r['issuer_states'][c][k]));values=[D(str(r['issuer_states'][x][k])) for x in group]
                v=F(2*sum(x<value for x in values)+sum(x==value for x in values)+1,2*(len(values)+1))
                assert F(r['ranks'][k][c])==v; ranks[k][c]=v;scalars+=1
        for name,score in [('EQ',ranks['EQ']),('M12_common',ranks['M12']),('EQ_M12',{c:(ranks['EQ'][c]+ranks['M12'][c])/2 for c in common})]:
            selection=sorted(common,key=lambda c:(-score[c],c))[:20]
            assert r['allocations'][name]['selected_issuers']==selection
            weights={s:D('.05')/len(members[c]) for c in selection for s in members[c]}
            assert {s:D(w) for s,w in r['allocations'][name]['weights'].items() if D(w)}==weights;targets+=1
    result={'status':'PASS_INDEPENDENT_COMMON_MASK_RANK_AND_TARGETS','periods':len(rows),'rank_scalars':scalars,'candidate_and_momentum_targets':targets,
            'decisions_sha256':hashlib.sha256((HERE/'formation/decisions.json').read_bytes()).hexdigest(),'orders_enabled':False}
    with output.open('x') as f:json.dump(result,f,indent=2)
    print(result)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);main(parser.parse_args().output)
