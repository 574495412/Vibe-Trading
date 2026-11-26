"""Offline input transformation; consumes native admitted narratives only.

Streaming capture/inference are engineering jobs. Partial inputs never qualify
as a completed factor test or an account result. Missing text is never zero.
"""
from collections import Counter
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import time

from src.quantlib.frozen_finbert import FrozenFinBert, file_sha

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / 'runtime'


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    partial = path.with_name(path.name + '.tmp')
    partial.write_text(json.dumps(value, indent=2) + '\n')
    partial.replace(path)


def validate_cached_result(result, event, source_path, model_identity):
    """Reuse a committed unchanged document, never reinterpret an unknown."""
    source = json.loads(source_path.read_text())
    if (result['event'] != event or source['event'] != event
            or result['source_result_sha256'] != file_sha(source_path)):
        raise ValueError('Cached inference/source event identity changed')
    if source['status'] == 'unknown':
        if result['status'] != 'unknown' or result['score'] is not None or result['reason'] != source.get('reason'):
            raise ValueError('Cached unknown source cannot become a score')
        return
    if source['status'] != 'text_ready' or result['status'] != 'scored':
        raise ValueError('Cached source/inference status mismatch')
    narrative = Path(source['narrative_path'])
    if result['narrative_sha256'] != source['narrative_sha256'] or file_sha(narrative) != source['narrative_sha256']:
        raise ValueError('Cached narrative identity changed')
    value = result['inference']
    probabilities = value['sentence_probabilities']
    count = len(json.loads(narrative.read_text())['sentences'])
    if value['model_identity'] != model_identity or value['sentences'] != count or len(probabilities) != count or not 1 <= count <= 64:
        raise ValueError('Cached classifier identity/sentence count mismatch')
    for row in probabilities:
        if len(row) != 3 or not all(math.isfinite(p) and 0 <= p <= 1 for p in row) or abs(sum(row)-1) >= 1e-5:
            raise ValueError('Cached classifier probabilities invalid')
    expected = sum(p[0]-p[1] for p in probabilities)/count
    if (not math.isfinite(result['score']) or not math.isfinite(value['score']) or abs(expected-result['score']) > 1e-12
            or abs(expected-value['score']) > 1e-12 or value['score_definition'] != 'equalmean(Ppositive-Pnegative)'):
        raise ValueError('Cached score arithmetic mismatch')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--resume-interrupted', action='store_true')
    args = parser.parse_args()
    audit = json.loads((ROOT / 'inference_audit.json').read_text())
    if audit['status'] != 'passed' or not audit['per_document_independence_exact']:
        raise ValueError('Exact inference audit required before corpus transform')
    native = ROOT.parents[1] / 'src/quantlib/frozen_finbert.py'
    if file_sha(native) != audit['native_owner_sha256']:
        raise ValueError('Audited inference implementation changed')
    protocol = json.loads((ROOT / 'protocol.json').read_text())
    if file_sha(ROOT / 'capture_manifest.json') != protocol['capture_manifest_sha256']:
        raise ValueError('Frozen event manifest changed')
    if file_sha(RUNTIME / 'nlp_packages.txt') != audit['nlp_packages_sha256']:
        raise ValueError('Audited package snapshot changed')
    events = json.loads((ROOT / 'capture_manifest.json').read_text())['events']
    destination = RUNTIME / 'sentiment'
    recovery = None
    if args.resume_interrupted:
        recovery = json.loads((RUNTIME / 'interruption_resume.json').read_text())
        if not recovery['prior_processes_absent_verified'] or not recovery['no_recorded_provider_denial']:
            raise ValueError('Explicit interrupted-process audit required')
    destination.mkdir(exist_ok=args.resume_interrupted)
    process = dict(pid=os.getpid(), started_at=now(), script=str(Path(__file__)),
                   script_sha256=file_sha(Path(__file__)), native_owner_sha256=file_sha(native),
                   protocol_sha256=file_sha(ROOT / 'protocol.json'),
                   cleaning_amendment_sha256=file_sha(ROOT / 'text_cleaning_implementation_amendment.json'),
                   audit_sha256=file_sha(ROOT / 'inference_audit.json'),
                   offline=os.environ.get('HF_HUB_OFFLINE') == '1')
    with (RUNTIME / 'inference_process.json').open('x') as output:
        json.dump(process, output, indent=2)
    if not process['offline']:
        raise ValueError('Offline-only inference required')
    model = FrozenFinBert(RUNTIME / 'model')
    model_known = datetime.fromisoformat(protocol['model']['conservative_model_known_at'].replace('Z', '+00:00'))
    counts = Counter()
    reasons = Counter()
    status = 'running'
    completed = 0
    reused = 0
    try:
        for event in events:
            path = RUNTIME / 'corpus' / event['key'] / 'result.json'
            cached_path = destination / (event['key'] + '.json')
            if cached_path.exists():
                if datetime.fromisoformat(event['known_at']) <= model_known:
                    raise ValueError('Cached model not known before event clock')
                if recovery is None or file_sha(cached_path) != recovery['cached_inference_hashes'].get(event['key']):
                    raise ValueError('No unaudited cache reuse or inference overwrite')
                cached = json.loads(cached_path.read_text())
                validate_cached_result(cached, event, path, model.identity)
                completed += 1
                reused += 1
                counts[cached['status']] += 1
                if cached.get('reason'):
                    reasons[cached['reason']] += 1
                continue
            while not path.exists() and not (RUNTIME / 'capture_terminal.json').exists():
                write_json(RUNTIME / 'inference_progress.json', dict(
                    status='waiting_for_source', pid=os.getpid(), updated_at=now(),
                    completed=completed, total=len(events), counts=dict(counts), next_event=event['key'],
                    cached_documents_reused=reused))
                time.sleep(5)
            if shutil.disk_usage(ROOT).free < protocol['capture']['minimum_free_bytes'] + 1024 * 1024:
                status = 'disk_floor'
                break
            result = dict(event=event, status='unknown', reason='source_unattempted', score=None)
            if path.exists():
                source = json.loads(path.read_text())
                if source['event'] != event:
                    raise ValueError('Source event identity mismatch')
                result.update(source_result_sha256=file_sha(path), reason=source.get('reason'))
                if source['status'] == 'text_ready':
                    if datetime.fromisoformat(event['known_at']) <= model_known:
                        raise ValueError('Model not known before event clock')
                    narrative_path = Path(source['narrative_path'])
                    if file_sha(narrative_path) != source['narrative_sha256']:
                        raise ValueError('Narrative identity changed')
                    sentences = json.loads(narrative_path.read_text())['sentences']
                    inference = model.score_document(sentences)
                    result.update(status='scored', reason=None, score=inference['score'], inference=inference,
                                  narrative_sha256=source['narrative_sha256'],
                                  historical_first_seen_certified=False)
            result['processed_at'] = now()
            write_json(destination / (event['key'] + '.json'), result)
            completed += 1
            counts[result['status']] += 1
            if result['reason']:
                reasons[result['reason']] += 1
            write_json(RUNTIME / 'inference_progress.json', dict(
                status='running', pid=os.getpid(), updated_at=now(), completed=completed,
                total=len(events), counts=dict(counts), reasons=dict(reasons), last_event=event['key'],
                cached_documents_reused=reused))
            if completed % 20 == 0:
                print(json.dumps(dict(completed=completed, counts=dict(counts))), flush=True)
        else:
            while not (RUNTIME / 'capture_terminal.json').exists():
                time.sleep(1)
            terminal = json.loads((RUNTIME / 'capture_terminal.json').read_text())
            status = 'complete' if terminal['status'] == 'complete' else 'partial_source_' + terminal['status']
    except BaseException as error:
        status = 'error_' + type(error).__name__
        raise
    finally:
        write_json(RUNTIME / 'inference_terminal.json', dict(
            status=status, completed=completed, total=len(events), unprocessed=len(events)-completed,
            counts=dict(counts), reasons=dict(reasons), completed_at=now(), pid=os.getpid(),
            native_accounts=0, factor_analysis_calls=0, predictive_power_validated=False,
            complete_input_manifest=file_sha(ROOT / 'capture_manifest.json'), cached_documents_reused=reused))


if __name__ == '__main__':
    main()
