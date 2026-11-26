import pytest
from parse_gkg import parse,FIELDS

def row():
    values={key:'' for key in FIELDS};values.update(record_id='20240131210000-1',date='20240131210000',source_collection='1',source_common_name='example.com',document_url='https://example.com/article',persons='Jane Smith',enhanced_persons='Jane Smith,7',organizations='Apple Inc',enhanced_organizations='Apple Inc,20',tone='-2,1,3,4,5,6,100')
    return '\t'.join(values[k] for k in FIELDS)

def test_codebook_orgs_are_separate_from_persons():
    result=parse(row(),'20240131210000')[0]
    assert result['organizations']=='Apple Inc' and result['enhanced_organizations']=='Apple Inc,20' and result['document_tone']==-2

@pytest.mark.parametrize('bad',[row()+'\t',row()+'\n'+row(),row().replace('20240131210000-1','20240131211500-1'),row().replace('-2,1,3','nan,1,3'),''])
def test_invalid_rows_reject(bad):
    with pytest.raises(ValueError):parse(bad,'20240131210000')
