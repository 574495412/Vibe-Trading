"""Resolve actual base implementation and reuse known fixed MIT license."""
import ast,os,json,urllib.request
from datetime import datetime,timezone
from pathlib import Path
from capture_source import HERE,COMMIT,sha,save

def main():
    assert not(HERE/'source_completion.json').exists()
    rows=json.loads((HERE/'source_receipts.json').read_text())
    assert len(rows)==7 and len([r for r in rows if r.get('status')==200])==6
    path='pypfopt/base/_base_optimizer.py';url='https://raw.githubusercontent.com/PyPortfolio/PyPortfolioOpt/'+COMMIT+'/'+path
    with urllib.request.urlopen(url,timeout=40)as response:body=response.read();status=response.status
    assert status==200
    target=HERE/'references/_base_optimizer.py';target.write_bytes(body)
    extra=dict(url=url,path=str(target),sha256=sha(target),status=status,bytes=len(body),retries=0,captured_at=datetime.now(timezone.utc).isoformat())
    old=json.loads((HERE.parent/'hrp_allocation_native_20261113_v1/source_receipts.json').read_text())
    license_row=next(r for r in old if Path(r.get('path','')).name=='LICENSE')
    assert sha(license_row['path'])==license_row['sha256'];license_path=HERE/'references/LICENSE';license_path.write_bytes(Path(license_row['path']).read_bytes())
    save(HERE/'source_completion.json',dict(additional_capture=extra,reused_license=license_row,
        preserved_failure='InitialLICENSE.txt404;actual known LICENSE reused,not retried;base_optimizer.py reexports actual base/_base_optimizer.py',
        downloaded_source_imported_or_executed=False))
    wants={'efficient_frontier.py':{'__init__','_validate_cov_matrix','_validate_expected_returns','_make_weight_sum_constraint','min_volatility','max_sharpe'},
        'expected_returns.py':{'returns_from_prices','mean_historical_return'},'risk_models.py':{'sample_cov','fix_nonpositive_semidefinite'},
        'objective_functions.py':{'portfolio_variance','sharpe_ratio'},'_base_optimizer.py':{'_make_output_weights','_solve_cvxpy_opt_problem','_map_bounds_to_constraints'}}
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    documents=[]
    for filename,names in wants.items():
        text=(HERE/'references'/filename).read_text();tree=ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node,ast.FunctionDef)and node.name in names:
                path=HERE/'references'/(filename+'__'+node.name+'.txt');path.write_text(ast.get_source_segment(text,node)+'\n')
                result=json.loads(DocReaderTool().execute(file_path=str(path)));assert result['status']=='ok'and not result['truncated'],path
                documents.append(result)
    save(HERE/'native_document_readback.json',documents)
    print('SOURCE_COMPLETE',len(documents),'native method reads',flush=True)

if __name__=='__main__':main()
