"""Capture known immutable optimizer source for rule extraction,not execution."""
from datetime import datetime,timezone
from pathlib import Path
import ast,hashlib,json,os,urllib.request

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
COMMIT='a6638d2e06dae6f444fd022cfd4b3c528902a85b'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')

def main():
    ref=HERE/'references';ref.mkdir(exist_ok=False);receipts=[]
    for name in['pypfopt/efficient_frontier/efficient_frontier.py','pypfopt/expected_returns.py',
                'pypfopt/risk_models.py','pypfopt/objective_functions.py','pypfopt/base_optimizer.py','pypfopt/__init__.py','LICENSE.txt']:
        url='https://raw.githubusercontent.com/PyPortfolio/PyPortfolioOpt/'+COMMIT+'/'+name
        row=dict(url=url,commit=COMMIT,source_path=name,captured_at=datetime.now(timezone.utc).isoformat(),retries=0)
        try:
            with urllib.request.urlopen(url,timeout=40)as response:body=response.read();row['status']=response.status
        except Exception as error:
            row['error']=repr(error);receipts.append(row);save(HERE/'source_receipts.json',receipts);raise
        target=ref/Path(name).name;target.write_bytes(body);row.update(path=str(target),sha256=sha(target),bytes=len(body));receipts.append(row)
        save(HERE/'source_receipts.json',receipts)
    excerpts=[]
    wants={'efficient_frontier.py':{'__init__','min_volatility','max_sharpe'},
        'expected_returns.py':{'returns_from_prices','mean_historical_return'},
        'risk_models.py':{'sample_cov','fix_nonpositive_semidefinite'},
        'objective_functions.py':{'portfolio_variance','sharpe_ratio'},
        'base_optimizer.py':{'_make_output_weights','_solve_cvxpy_opt_problem','_map_bounds_to_constraints'}}
    for filename,names in wants.items():
        body=(ref/filename).read_text();tree=ast.parse(body)
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))and node.name in names:
                excerpts.append((filename+'__'+node.name,ast.get_source_segment(body,node)))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    documents=[]
    for name,body in excerpts:
        path=ref/(name+'.txt');path.write_text(body+'\n')
        result=json.loads(DocReaderTool().execute(file_path=str(path)))
        assert result['status']=='ok'and not result['truncated'],name
        documents.append(result)
    save(HERE/'native_document_readback.json',documents)
    print('SOURCE_CAPTURED',len(receipts),'files',len(documents),'actualmethod reads',flush=True)

if __name__=='__main__':main()
