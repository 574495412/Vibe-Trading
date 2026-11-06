from decimal import Decimal as D
from fractions import Fraction
from .prepare import allocations, rank


def fixture(n=21):
    members={f'{i:03}':[f'S{i}'] for i in range(n)}
    rows={c:{'EQ':str(int(c)-10),'M12':str(int(c)),'excluded':None} for c in members}
    sectors=dict.fromkeys(members,'sector')
    return rows,members,sectors,[s for g in members.values() for s in g]+['SPY','QQQ','QUAL','MTUM']


def test_ties_are_exact_and_loss_improvement_is_rankable():
    assert rank({'x':'-1','a':'-1','b':'0'})=={'a':Fraction(3,8),'x':Fraction(3,8),'b':Fraction(3,4)}


def test_missing_or_restricted_is_not_zero_and_sector_threshold_is_shared():
    rows,members,sectors,symbols=fixture(10)
    rows['000']['EQ']=None
    result,common,_=allocations(rows,members,sectors,symbols)
    assert common==set() and result['EQ']['target_gross']=='0'
    rows['000']['EQ']='-10';rows['001']['excluded']='halt_known_now'
    assert allocations(rows,members,sectors,symbols)[1]==set()


def test_fixed20_slots_and_multiple_classes_share_one_issuer_slot():
    rows,members,sectors,symbols=fixture()
    members['020']=['S20','S20B'];symbols.append('S20B')
    result,common,_=allocations(rows,members,sectors,symbols)
    assert len(common)==21 and len(result['EQ']['selected_issuers'])==20
    assert result['EQ']['selected_issuers'][0]=='020' and '000' not in result['EQ']['selected_issuers']
    assert D(result['EQ']['weights']['S20'])==D('.025')==D(result['EQ']['weights']['S20B'])
    assert D(result['EQ']['target_gross'])==1
    assert all(D(result['EQ_M12']['weights'][s])<=D('.05') for s in symbols)
