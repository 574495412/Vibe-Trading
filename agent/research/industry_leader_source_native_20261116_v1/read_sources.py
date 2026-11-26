"""Read pinned code and extract classification facts without importing it."""
import ast
import hashlib
import json
import os
from pathlib import Path
from capture_source import HERE,ROOT


def literal_condition(node,sic):
    if isinstance(node,ast.Constant)and type(node.value)is int:return node.value
    if isinstance(node,ast.Name)and node.id=='sic':return sic
    if isinstance(node,ast.BoolOp):
        values=[bool(literal_condition(v,sic))for v in node.values]
        if isinstance(node.op,ast.Or):return any(values)
        if isinstance(node.op,ast.And):return all(values)
    if isinstance(node,ast.Compare):
        a=literal_condition(node.left,sic)
        for op,value in zip(node.ops,node.comparators):
            b=literal_condition(value,sic)
            if isinstance(op,ast.LtE):ok=a<=b
            elif isinstance(op,ast.Lt):ok=a<b
            elif isinstance(op,ast.Eq):ok=a==b
            else:raise ValueError('Unsupported source comparison')
            if not ok:return False
            a=b
        return True
    raise ValueError('Only integer SIC comparisons and boolean combinations are allowed')


def main():
    assert not(HERE/'source_admission.json').exists()
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    source=HERE/'references/sicff.py';tree=ast.parse(source.read_text())
    function=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='get_ff48')
    chain=next(n for n in function.body if isinstance(n,ast.If)and len(n.body)==1
               and isinstance(n.body[0],ast.Return)and isinstance(n.body[0].value,ast.Constant)
               and type(n.body[0].value.value)is int)
    branches=[];node=chain
    while isinstance(node,ast.If):
        assert len(node.body)==1 and isinstance(node.body[0],ast.Return)
        group=node.body[0].value.value;assert type(group)is int and 1<=group<=48
        branches.append((node.test,group))
        assert len(node.orelse)==1
        node=node.orelse[0]
    assert len(branches)==48 and isinstance(node,ast.Return)
    mapping={}
    for sic in range(10000):
        selected=[group for condition,group in branches if literal_condition(condition,sic)]
        assert len(selected)<=1,(sic,selected)
        if selected:mapping[f'{sic:04d}']=selected[0]
    (HERE/'references/ff48_mapping.json').write_text(json.dumps(mapping,sort_keys=True,indent=2)+'\n')
    rank_tree=ast.parse((HERE/'references/stata_replication.py').read_text())
    rank=next(n for n in rank_tree.body if isinstance(n,ast.FunctionDef)and n.name=='relrank')
    rank_text=ast.get_source_segment((HERE/'references/stata_replication.py').read_text(),rank)
    (HERE/'references/source_relrank.txt').write_text(rank_text+'\n')
    receipts=[]
    for name in ['IndRetBig.py','IndRetBig.do','EarnSupBig.py','EarnSupBig.do','sicff.py','source_relrank.txt']:
        path=HERE/'references'/name
        if name=='sicff.py':
            path=HERE/'references/source_ff48.txt'
            path.write_text(ast.get_source_segment(source.read_text(),function)+'\n')
        body=path.read_text()
        pieces=[body[i:i+10000]for i in range(0,len(body),10000)]
        assert ''.join(pieces)==body
        for i,piece in enumerate(pieces):
            part=path if len(pieces)==1 else path.with_name(path.stem+'_part'+str(i+1)+'.txt')
            if len(pieces)>1:part.write_text(piece)
            result=json.loads(DocReaderTool().execute(file_path=str(part)))
            assert result['status']=='ok'and not result['truncated'],name
            assert result['text']==piece
            receipts.append(result)
    (HERE/'native_document_readback.json').write_text(json.dumps(receipts,indent=2)+'\n')
    admission=dict(primary='Pinned Python IndRetBig source;not the different Stata boundary variant',
        leader_rank='average rank divided by count of nonmissing market cap,strictly>0.7',
        recipient_rank='strictly<0.7;exact0.7 is excluded from both groups',
        source_discrepancy='Stata includes rank>=0.7 leaders;Python includes>0.7. Preserve both,do not silently fix after results',
        leader_return='Same completed calendar month arithmetic mean,not cap weighted,no additional lag',
        industry='Literal pinned FF48 SIC mapping,not prior2digitSIC peers',mapping_entries=len(mapping),
        classification_extraction='Whitelisted integer comparison/boolean AST facts;source module never imported/executed',
        author_classification_download='One TLS failure retained;no author mapping certification or retry',
        EarnSupBig='Source requires specific EPS before extraordinary items and long seasonal history;cached parentincome is not a substitute;not implemented',
        local_adaptations=['Fixed2022US495/anchored2022SEC SIC instead of contemporaneousCRSP universe/SIC',
            'Reported share times nominal price proxy instead of source current company market equity',
            'Nominal price-return input excludes cash dividends rather than CRSPret',
            'Strict known own return/cap and baseline eligibility for recipients;source can assign group mean to missing own data'],
        before_new_scores_or_outcomes=True,github_license='GPL-2.0 reference archive;independent mathematical native implementation')
    (HERE/'source_admission.json').write_text(json.dumps(admission,indent=2)+'\n')
    print('PINNED_SOURCE_READ',len(receipts),'documents',len(mapping),'SIC facts',flush=True)


if __name__=='__main__':main()
