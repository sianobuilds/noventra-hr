#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
source .venv/bin/activate
if ! python -c 'import pypdf' >/dev/null 2>&1; then
  python -m pip install pypdf || echo 'PDF optional package unavailable; other functions remain usable.'
fi
python verify_local.py
exec python serve.py
