#!/usr/bin/env bash
# Recreate the research environment inside this checkout, without activating
# or modifying a shell profile. Run: bash scripts/setup-research-env.sh
# Requires Python 3.11; override its executable with VIBE_RESEARCH_PYTHON.
# Package installation may access the configured Python package index. This
# script does not run research, fetch market data, start services, or trade.
set -euo pipefail

research_repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
research_venv="$research_repo/.venv"
research_lock="$research_repo/requirements-lock.txt"
research_extras="$research_repo/research/official_baseline_20261105_v1/environment_extras.txt"

if [[ ! -f "$research_repo/pyproject.toml" || ! -f "$research_lock" || ! -f "$research_extras" ]]; then
    printf '%s\n' 'Missing project metadata or dependency files; run this script from its repository checkout.' >&2
    exit 1
fi
if [[ -L "$research_venv" ]]; then
    printf '%s\n' 'Refusing a symlinked .venv: the research environment must live in this checkout.' >&2
    exit 1
fi

if [[ ! -e "$research_venv" ]]; then
    research_bootstrap="${VIBE_RESEARCH_PYTHON:-python3.11}"
    if ! command -v "$research_bootstrap" >/dev/null 2>&1; then
        printf '%s\n' 'Python 3.11 is required. Set VIBE_RESEARCH_PYTHON to its executable path.' >&2
        exit 1
    fi
    "$research_bootstrap" -I -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) else "Python 3.11 is required; no environment was created.")'
    "$research_bootstrap" -I -m venv "$research_venv"
fi

research_python="$research_venv/bin/python"
if [[ ! -x "$research_python" ]]; then
    printf '%s\n' 'Existing .venv has no usable Python. It was left unchanged; choose how to repair it before retrying.' >&2
    exit 1
fi
"$research_python" -I -c 'import pathlib, sys; expected = pathlib.Path(sys.argv[1]).resolve(); sys.exit(0 if sys.version_info[:2] == (3, 11) and sys.prefix != sys.base_prefix and pathlib.Path(sys.prefix).resolve() == expected else "Existing .venv must be a repository-local Python 3.11 virtual environment; it was left unchanged.")' "$research_venv"

# Keep package caches in the project too; never rewrite HOME or user config.
export PIP_CACHE_DIR="$research_venv/pip-cache"
export PIP_DISABLE_PIP_VERSION_CHECK=1
export PYTHONNOUSERSITE=1

printf '%s\n' "Installing the official hash-locked runtime into $research_venv"
"$research_python" -I -m pip install --require-hashes --no-deps -r "$research_lock"
printf '%s\n' 'Installing the pinned research/dev supplement'
"$research_python" -I -m pip install --no-deps -r "$research_extras"
printf '%s\n' 'Installing this checkout as an editable package without dependency resolution or build isolation'
"$research_python" -I -m pip install --no-deps --no-build-isolation -e "$research_repo"
"$research_python" -I -m pip check

# The version smoke check uses a private runtime root. It does not inspect or
# initialize the operator's existing application settings or research stores.
(
    unset PYTHONPATH
    export VIBE_TRADING_HOME="$research_venv/setup-check"
    export VIBE_TRADING_HYPOTHESES_PATH="$research_venv/setup-check/hypotheses.json"
    export VIBE_TRADING_STRATEGY_STORE_DB_PATH="$research_venv/setup-check/strategy_store.db"
    "$research_venv/bin/vibe-trading" --version
)

printf '%s\n' "Research environment ready: $research_python"
printf '%s\n' 'Use .venv/bin/python and .venv/bin/vibe-trading explicitly; no shell activation is required.'
