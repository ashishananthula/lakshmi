"""Shared paths and chart style for the Review 2 evidence folders.

Every script in review2/ reads the original data READ-ONLY (kotakn folder, data_cache/, pretest/results) and writes
only into its own outputs/ sub-folder. Run any script from the project root, e.g.
    python review2/01_data_preprocessing_feature_engineering/parse_raw_data.py
"""
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from astraquant import config as C  # noqa: E402

KOTAK = C.KOTAK
FYERS = KOTAK / "data/historical/fyers/nifty500_full/2021-10-29_to_2026-10-29/three_years"
MINUTE_DIR, DAILY_DIR = FYERS / "1", FYERS / "1D"
NEWS = KOTAK / "data/news"
ZOO, INTEG, MODELS = C.ZOO, C.INTEG, C.MODELS

PAL = dict(bg="#F7F0E6", ink="#23302D", teal="#24403B", sage="#4F7466", gold="#A8823F", red="#B0553F", grid="#DCCDB3",
           light="#A8C0B2", sand="#EFE4D3")
plt.rcParams.update({"figure.facecolor": PAL["bg"], "axes.facecolor": PAL["bg"], "axes.edgecolor": PAL["grid"],
                     "axes.labelcolor": PAL["ink"], "xtick.color": PAL["ink"], "ytick.color": PAL["ink"], "axes.grid": True,
                     "grid.color": PAL["grid"], "grid.linewidth": 0.6, "font.size": 11, "axes.titleweight": "bold",
                     "axes.titlecolor": PAL["teal"], "axes.spines.top": False, "axes.spines.right": False})

# Feature groups by name prefix (same rule as the platform)
GROUPS = [("f_", "Corporate filings"), ("e_", "Results calendar"), ("q_", "Fundamentals"), ("d_", "Delivery & volume"),
          ("o_", "Derivatives (F&O)"), ("b_", "Bulk & block deals")]


def group_of(name: str) -> str:
    for p, g in GROUPS:
        if name.startswith(p):
            return g
    return "Price & volatility"


def out_dir(script_file: str) -> Path:
    d = Path(script_file).resolve().parent / "outputs"
    d.mkdir(exist_ok=True)
    return d


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
