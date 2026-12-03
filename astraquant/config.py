import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _source_dir() -> Path:
    """Read-only market data folder. Order: ASTRA_SOURCE_DIR, then <project>/source_data (portable bundle, e.g. on
    macOS), then the original Windows location."""
    env = os.environ.get("ASTRA_SOURCE_DIR")
    if env:
        return Path(env)
    local = ROOT / "source_data"
    if (local / "data").is_dir():
        return local
    return Path(r"C:\Users\sreeu\OneDrive\Desktop\kotakn")


# Source data (read-only)
KOTAK = _source_dir()
DAILY_DIR = KOTAK / "data" / "historical" / "fyers" / "nifty500_full" / "2021-10-29_to_2026-10-29" / "three_years" / "1D"

# Platform folders
CACHE = ROOT / "data_cache"
OUT = ROOT / "outputs"
ZOO = ROOT / "pretest" / "results" / "zoo"            # walk-forward model scores (models_zoo.py)
INTEG = ROOT / "pretest" / "results" / "integrated"   # integrated model + RL exposure (integrate.py)
MODELS = ROOT / "pretest" / "models"                  # trained model files
for p in (CACHE, OUT):
    p.mkdir(exist_ok=True)

CAPITAL = 1_000_000            # Rs 10 lakh
ALLOC_AI = 0.5                 # share of capital for the intraday AI sleeve (rest -> momentum sleeve)

# Costs
DELIVERY_COST_BPS = 12         # per side: STT 0.1% + exchange + stamp + GST + slippage
# Intraday AI sleeve: costs + stops are already inside each trade's net return (r_v2)

# AI model
HYBRID_WEIGHTS = {"LightGBM": 0.50, "MLP": 0.25, "LSTM": 0.25}
POOL, N_PICKS = 30, 8

# Momentum model
MOM_TOP_N = 20
MOM_BAD_REGIME_SCALE = 0.5
