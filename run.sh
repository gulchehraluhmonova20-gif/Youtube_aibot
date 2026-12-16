#!/usr/bin/env bash
# KanalAI bot + WebApp ni ishga tushirish.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "Virtual muhit yaratilmoqda..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip -q
  .venv/bin/pip install -r requirements.txt -q
fi

exec .venv/bin/python main.py
