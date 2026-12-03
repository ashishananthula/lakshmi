#!/usr/bin/env bash
# Lakshmi - one-time setup on macOS. Run from the project folder:   bash setup_mac.sh
# Creates a private Python environment in .venv, installs the pinned packages and runs a short self-check.
set -euo pipefail
cd "$(dirname "$0")"

echo "== Lakshmi setup (macOS) =="
ARCH="$(uname -m)"
if [ "$ARCH" != "arm64" ] && [ "${LAKSHMI_FORCE:-0}" != "1" ]; then
  echo "This Mac has an Intel chip ($ARCH). PyTorch no longer ships Intel-Mac builds for the version this project"
  echo "was trained with, so the pinned install will fail. Use an Apple Silicon Mac (M1 or newer), or ask for an"
  echo "Intel-compatible build. To try anyway:  LAKSHMI_FORCE=1 bash setup_mac.sh"
  exit 1
fi

PY=""
for c in python3.11 /opt/homebrew/bin/python3.11 /usr/local/bin/python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1; then
    v="$("$c" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
    if [ "$v" = "3.11" ]; then PY="$c"; break; fi      # the pinned packages were resolved for Python 3.11 only
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.11 was not found. Install it, then run this script again:"
  echo "    brew install python@3.11        (needs Homebrew: https://brew.sh)"
  echo "  or download the macOS installer for Python 3.11 from https://www.python.org/downloads/"
  exit 1
fi
echo "Using $("$PY" --version) at $(command -v "$PY")"

if [ ! -d .venv ]; then "$PY" -m venv .venv; fi
./.venv/bin/python -m pip install --upgrade pip >/dev/null
echo "Installing packages (PyTorch is large - this can take several minutes)..."
./.venv/bin/python -m pip install -r requirements-portable.txt

export KMP_DUPLICATE_LIB_OK=TRUE      # PyTorch and LightGBM each bring an OpenMP runtime on macOS

# LightGBM must share PyTorch's OpenMP runtime: with Homebrew's libomp loaded beside it, loading the model segfaults.
LGB_LIB=.venv/lib/python3.11/site-packages/lightgbm/lib/lib_lightgbm.dylib
if otool -L "$LGB_LIB" | grep -q "@rpath/libomp.dylib"; then
  install_name_tool -change @rpath/libomp.dylib @loader_path/../../torch/lib/libomp.dylib "$LGB_LIB"
  codesign -f -s - "$LGB_LIB"          # macOS refuses to load a changed library until it is re-signed
fi

echo "== Self-check =="
if ! ./.venv/bin/python -c "import lightgbm" 2>/tmp/lakshmi_lgb_err.txt; then
  echo "LightGBM could not load. It usually needs the OpenMP library on macOS:"
  echo "    brew install libomp"
  echo "then run  bash setup_mac.sh  again. Details:"; tail -3 /tmp/lakshmi_lgb_err.txt
  exit 1
fi
./.venv/bin/python - <<'PYEOF'
import sys
from astraquant import config as C, data
print("market data folder:", C.KOTAK)
missing = [str(p) for p in (C.DAILY_DIR, C.DAILY_DIR.parent / "1", C.MODELS / "lightgbm.txt", C.ZOO / "scores.parquet") if not p.exists()]
if any("1D" in m or "models" in m or "zoo" in m for m in missing):
    sys.exit("Missing required files: " + ", ".join(missing))
if missing:
    print("NOTE: 1-minute price files are not here yet (" + missing[0] + ").")
    print("      Unzip lakshmi_data.zip into this folder to get intraday charts and order simulation.")
p = data.load_daily()
print("daily prices:", p["close"].shape[1], "stocks,", p["close"].shape[0], "days")
from astraquant.live import LiveEngine
le = LiveEngine()
d = le.days()[-1]
o = le.run_day(d)
print("AI engine OK: session", d, "->", len(o["picks"]), "picks, capital used", round(100 * o["exposure"]), "%")
PYEOF
echo "== Web server check (starts the app in test mode; about a minute) =="
MIN_DIR="source_data/data/historical/fyers/nifty500_full/2021-10-29_to_2026-10-29/three_years/1"
if [ -d "$MIN_DIR" ]; then SEL="ai_symbol_signal or search_quotes_movers_candles or account_and_holdings"; else SEL="ai_symbol_signal or account_and_holdings"; fi
if [ -f source_data/SAMPLE_DATA ]; then echo "NOTE: this copy has SAMPLE price data - 1-minute charts cover the last 30 sessions only."; fi
if ! ./.venv/bin/python -m pytest tests/test_broker.py -q -p no:cacheprovider -k "$SEL"; then
  echo
  echo "The web server check FAILED. Do not rely on the app yet - copy the error above and ask for help."
  exit 1
fi
echo
echo "Setup finished. Start the app with:   bash run_mac.sh"
echo "Optional full test run (about 2 minutes):   ./.venv/bin/python -m pytest tests -q"
