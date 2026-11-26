"""Frozen semantic gate, before any real historical statement inference."""
from datetime import datetime, timezone
from common import HERE, read, save, sha
from src.quantlib.frozen_nli import FrozenPolicyNLI


def main():
    assert not (HERE/'semantic_preflight.json').exists()
    assert sha(HERE/'protocol.json') == '28aaa35411c589a434174fc720127548374278b3aed1d45485c5edd0b3017aa0'
    protocol = read(HERE/'protocol.json')
    save(HERE/'runtime/preflight_started.json',dict(at=datetime.now(timezone.utc).isoformat(),
         protocol_sha256=sha(HERE/'protocol.json'),implementation_sha256=sha(HERE.parents[1]/'src/quantlib/frozen_nli.py')))
    model = FrozenPolicyNLI(HERE/'runtime/model')
    rows = []
    for probe in protocol['semantic_probes']:
        row = dict(**probe, result=model.score(probe['text']))
        row['correct'] = row['expected'] == row['result']['stance']
        rows.append(row)
        save(HERE/'runtime/preflight_partial.json',rows)
        print('PROBE',len(rows),row['expected'],row['result']['stance'],row['result']['scores'],flush=True)
    correct = sum(r['correct'] for r in rows)
    passed = correct >= 5 and all(any(r['expected']==s and r['correct'] for r in rows) for s in ['hawkish','dovish'])
    save(HERE/'semantic_preflight.json',dict(at=datetime.now(timezone.utc).isoformat(),rows=rows,
         correct=correct,total=6,passed=passed,model_identity=model.identity,
         historical_statements_inferred=0,financial_accounts=0,bench_records=0,
         semantic_accuracy_is_not_financial_accuracy=True))
    print('SEMANTIC_GATE',correct,passed,flush=True)


if __name__ == '__main__': main()
