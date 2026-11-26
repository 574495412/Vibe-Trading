"""Quarantine a pure source method for arithmetic diagnostics,never accounts."""
import ast
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.decomposition import PCA
from bs4 import BeautifulSoup


def source_code():
    path=Path(__file__).resolve().parent/'references/embedded_backtest.html'
    soup=BeautifulSoup(path.read_bytes(),'html.parser')
    matches=[]
    for node in soup.find_all(['pre','code']):
        text=node.get_text()
        if 'class PcaStatArbitrageAlgorithm' in text:
            text=text.replace('\\n','\n');matches.append(text)
    unique=set(matches)
    if len(unique)!=1:raise ValueError('Exactly one complete embedded source class required')
    code=unique.pop();ast.parse(code)
    return code


def reference(prices):
    tree=ast.parse(source_code())
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef))
    function=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='GetWeights')
    # Change only the final return: expose existing pure-method intermediates,
    # preserving its original PCA,constant OLS and sample-SD computations.
    assert isinstance(function.body[-1],ast.Return)
    function.body[-1]=ast.Return(value=ast.Tuple(elts=[ast.Name(id='zscores',ctx=ast.Load()),
        ast.Name(id='resids',ctx=ast.Load()),ast.Name(id='factors',ctx=ast.Load())],ctx=ast.Load()))
    module=ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[]))
    namespace={'np':np,'pd':pd,'sm':sm,'PCA':PCA}
    exec(compile(module,'quarantined_source_GetWeights','exec'),namespace)
    return namespace['GetWeights'](SimpleNamespace(num_components=3),prices)
