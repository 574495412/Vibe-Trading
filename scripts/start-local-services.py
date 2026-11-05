#!/usr/bin/env python3
"""Install/start the official local Web app and optionally the prepared paper service.

macOS, from a source checkout:
  .venv/bin/python scripts/start-local-services.py
  .venv/bin/python scripts/start-local-services.py --include-paper

Build frontend/ first with the project's locked npm dependencies. The optional
paper flag requires the operator's existing credential file, execution release,
and authenticated paper diagnostic. It neither creates trading permission nor
copies credentials. Raw broker results and secrets stay outside Git.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys


def install(label, config):
    path = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with path.open('rb') as stream:
            existing = plistlib.load(stream)
        if existing != config:
            raise RuntimeError('Existing launch configuration differs; review it before replacement: ' + str(path))
    else:
        with path.open('wb') as stream:
            plistlib.dump(config, stream)
        path.chmod(0o600)
    domain = 'gui/' + str(os.getuid())
    running = subprocess.run(['launchctl', 'print', domain + '/' + label], capture_output=True).returncode == 0
    if not running:
        subprocess.run(['launchctl', 'bootstrap', domain, str(path)], check=True)
    else:
        subprocess.run(['launchctl', 'kickstart', domain + '/' + label], check=True)
    return {'label': label, 'plist': str(path), 'started': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-paper', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('This installer uses macOS launchd; use vibe-trading serve directly on other systems.')
    repo = Path(__file__).resolve().parent.parent
    runtime = Path.home() / '.vibe-trading'
    runtime.mkdir(exist_ok=True)
    python = repo / '.venv/bin/python'
    cli = repo / '.venv/bin/vibe-trading'
    if not python.exists() or not cli.exists() or not (repo / 'frontend/dist/index.html').exists():
        parser.error('Install the project in .venv and build frontend/ before starting.')
    common = {'WorkingDirectory': str(repo), 'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 30}
    web = {**common, 'Label': 'com.vibetrading.web',
           'ProgramArguments': [str(cli), 'serve', '--host', '127.0.0.1', '--port', '8899'],
           'EnvironmentVariables': {'PYTHONUNBUFFERED': '1', 'VIBE_TRADING_CHANNELS_AUTO_START': 'false'},
           'StandardOutPath': str(runtime / 'web.stdout.log'), 'StandardErrorPath': str(runtime / 'web.stderr.log')}
    results = [install(web['Label'], web)]
    if args.include_paper:
        root = runtime / 'longbridge-paper-10000'
        release = json.loads((root / 'execution_release.json').read_text())
        if release.get('paper_execution_enabled') is not True or release.get('real_orders_enabled') is not False:
            raise RuntimeError('Prepared paper-only execution release required')
        if not all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == h for p,h in release['source_hashes'].items()):
            raise RuntimeError('Prepared paper source/diagnostic hashes changed; review a new release first')
        for p in [repo / '.env.longbridge-paper', root / 'notification.env']:
            if not p.is_file() or p.is_symlink() or p.stat().st_mode & 0o077:
                raise RuntimeError('Private credential/notification file with mode 600 required')
        paper = {**common, 'Label': 'com.vibetrading.longbridge-paper-10000',
                 'ProgramArguments': [str(python), '-m', 'src.trading.longbridge_paper_runtime', '--credentials',
                    str(repo / '.env.longbridge-paper'), '--root', str(root), '--notification-env', str(root / 'notification.env')],
                 'EnvironmentVariables': {'PYTHONPATH': str(repo / 'agent'), 'PYTHONUNBUFFERED': '1'},
                 'ProcessType': 'Background', 'StandardOutPath': str(root / 'service.stdout.log'),
                 'StandardErrorPath': str(root / 'service.stderr.log')}
        results.append(install(paper['Label'], paper))
    print(json.dumps({'url': 'http://127.0.0.1:8899', 'services': results}, indent=2))


if __name__ == '__main__':
    main()
