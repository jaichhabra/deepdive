#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' ||
    { echo "Deepdive needs Python 3.10 or later, from python.org."; exit 1; }
  echo "Setting up Deepdive. The first time takes a few minutes."
  python3 -m venv .venv || exit 1
fi
# setup runs again only when requirements.txt changes
if ! cmp -s requirements.txt .venv/installed-requirements.txt; then
  echo "Installing what Deepdive needs..."
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || exit 1
  cp requirements.txt .venv/installed-requirements.txt
fi
exec .venv/bin/python -m deepdive
