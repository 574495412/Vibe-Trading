"""Explicit recovery of stopped research jobs; preserve history and valid cache.

No provider-denied source is retried. Detached local research processes survive
an ordinary tool-session interruption; this does not install a system service.
"""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from src.quantlib.frozen_finbert import file_sha, validate_model_inputs

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / 'runtime'


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def verify_stopped(process):
    observed = subprocess.run(['ps', '-p', str(int(process['pid'])), '-o', 'command='],
                              capture_output=True, text=True)
    if observed.returncode == 0:
        raise RuntimeError('Prior PID still exists;no overlapping writer allowed')
    return dict(pid=process['pid'], command_absent=True, observed_returncode=observed.returncode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--launch', action='store_true')
    args = parser.parse_args()
    if shutil.disk_usage(HERE).free < 4 * 1024**3:
        raise RuntimeError('Require4GiB free before recovery')
    if any((RUNTIME / (p+'_terminal.json')).exists() for p in ['capture', 'inference', 'pipeline']):
        raise RuntimeError('Terminal attempts require their own explicit audit,not interrupted recovery')
    old = {p: json.loads((RUNTIME / (p+'_process.json')).read_text()) for p in ['capture','inference','pipeline']}
    observations = {p:verify_stopped(value) for p,value in old.items()}
    scorer = HERE / 'score_corpus.py'
    drift = {p:dict(prior=h, current=file_sha(Path(p))) for p,h in old['pipeline']['owner_source_hashes'].items()
             if file_sha(Path(p)) != h}
    if set(drift) - {str(scorer)}:
        raise RuntimeError('Unexplained frozen source drift')
    validate_model_inputs(RUNTIME / 'model')
    audit = json.loads((HERE / 'inference_audit.json').read_text())
    identity = audit['first_output']['model_identity']
    spec = importlib.util.spec_from_file_location('interrupted_score_cache_verifier', scorer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    manifest = json.loads((HERE / 'capture_manifest.json').read_text())
    events = {e['key']:e for e in manifest['events']}
    complete, incomplete, denied = {}, [], []
    for directory in sorted((RUNTIME / 'corpus').iterdir()):
        result = directory / 'result.json'
        for receipt in directory.glob('*.receipt.json'):
            if json.loads(receipt.read_text())['status_code'] in (403,429):
                denied.append(str(receipt))
        if result.exists():
            complete[directory.name] = file_sha(result)
        else:
            incomplete.append(directory)
    if denied:
        raise RuntimeError('Recorded provider denial prevents recovery')
    cached = {}
    for path in (RUNTIME / 'sentiment').glob('*.json'):
        value = json.loads(path.read_text())
        module.validate_cached_result(value, events[path.stem], RUNTIME/'corpus'/path.stem/'result.json', identity)
        cached[path.stem] = file_sha(path)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    history = RUNTIME / ('interrupted_'+stamp)
    history.mkdir(exist_ok=False)
    saved = {}
    for prefix in ['capture','inference','pipeline','archive']:
        for suffix in ['process','progress','terminal']:
            path = RUNTIME / (prefix+'_'+suffix+'.json')
            if path.exists():
                saved[str(path)] = file_sha(path)
                path.rename(history / path.name)
    old_recovery = RUNTIME / 'interruption_resume.json'
    if old_recovery.exists():
        old_recovery.rename(history / old_recovery.name)
    # Only uncommitted event directories move. They may represent an in-flight
    # request; absence of a response is never described as proof of zero GETs.
    quarantine = history / 'uncommitted_corpus'
    quarantine.mkdir()
    unfinished = []
    for directory in incomplete:
        unfinished.append(dict(key=directory.name, files=[p.name for p in directory.iterdir()],
                               prior_request_may_have_been_sent=True))
        directory.rename(quarantine / directory.name)
    proof = dict(at=datetime.now(timezone.utc).isoformat(), history=str(history),
        reason='explicit goal continuation after tool/turn interruption and verified absent processes',
        prior_processes_absent_verified=True, observations=observations,
        no_recorded_provider_denial=True, cached_inference_hashes=cached,
        completed_source_result_hashes=complete, uncommitted_events_preserved=unfinished,
        preserved_process_state_hashes=saved, audited_orchestration_source_changes=drift,
        numerical_model_and_input_protocol_unchanged=True,
        model_manifest_sha256=file_sha(RUNTIME/'model/COMPLETE.json'),
        input_protocol_sha256=file_sha(HERE/'protocol.json'),
        validation_protocol_sha256=file_sha(HERE/'validation_protocol.json'),
        no_new_financial_results=True)
    save(RUNTIME/'interruption_resume.json', proof)
    print(json.dumps(dict(history=str(history), sources_reused=len(complete), scores_reused=len(cached),
                          uncommitted_events=len(incomplete), provider_denials=0)), flush=True)
    if not args.launch:
        return
    jobs = []
    def launch(name, interpreter, arguments):
        log = HERE / (name+'_recovered_'+stamp+'.log')
        with log.open('x') as output:
            child = subprocess.Popen([str(interpreter), '-u', *arguments], cwd=HERE.parents[2],
                env=dict(os.environ, PYTHONPATH=str(HERE.parents[1]), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1'),
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                start_new_session=True, close_fds=True)
        jobs.append(dict(name=name, pid=child.pid, log=str(log), arguments=arguments))
        save(RUNTIME/'recovery_launched_jobs.json', dict(jobs=jobs, history=str(history)))
        deadline = time.monotonic()+15
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError(name+' exited;inspect preserved log,do not auto-restart')
            try:
                process = json.loads((RUNTIME/(name+'_process.json')).read_text())
                if process['pid'] == child.pid:
                    return
            except (FileNotFoundError,json.JSONDecodeError):
                pass
            time.sleep(.1)
        raise RuntimeError(name+' process registration not yet observed;no duplicate launch')
    launch('capture', sys.executable, [str(HERE/'capture_corpus.py')])
    launch('inference', RUNTIME/'nlp_env/bin/python', [str(scorer),'--resume-interrupted'])
    launch('pipeline', sys.executable, [str(HERE/'advance_when_ready.py')])
    print(json.dumps(dict(launched=jobs)), flush=True)


if __name__ == '__main__':
    main()
