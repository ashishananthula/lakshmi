#!/usr/bin/env bash
# Lakshmi - start the web app on macOS.
#   bash run_mac.sh          teal-black look on http://localhost:8611
#   bash run_mac.sh blue     blue-white look on http://localhost:8610
# Stop with Ctrl+C. Run setup_mac.sh once before the first start.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then echo "Run  bash setup_mac.sh  first."; exit 1; fi

export KMP_DUPLICATE_LIB_OK=TRUE          # PyTorch and LightGBM each bring an OpenMP runtime on macOS
export ASTRA_NO_LOGIN="${ASTRA_NO_LOGIN:-0}"   # 0 = require sign-in. Set 1 for no sign-in page (local use only).
if [ "${1:-teal}" = "blue" ]; then
  PORT=8610; unset ASTRA_THEME || true
else
  PORT=8611; export ASTRA_THEME=teal
fi
echo "Lakshmi is starting on http://localhost:$PORT  (Ctrl+C to stop)"
( sleep 6; open "http://localhost:$PORT" >/dev/null 2>&1 || true ) &
exec ./.venv/bin/python -m uvicorn server.app:app --port "$PORT"
