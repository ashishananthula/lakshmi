"""Paths, time helpers, JSON helpers and the runtime settings store (DB-backed, audited)."""
import json, math, os, datetime as dt
from pathlib import Path

import numpy as np


_made = set()


def data_dir() -> Path:
    base = os.environ.get("ASTRA_DATA_DIR") or os.path.join(os.environ.get("LOCALAPPDATA", str(Path.home())), "AstraQuant")
    p = Path(base)
    if base not in _made:
        for sub in ("", "secrets", "backups", "model_store", "logs", "exports"):
            (p / sub).mkdir(parents=True, exist_ok=True)
        _made.add(base)
    return p


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def now_iso() -> str:
    return now().isoformat(timespec="milliseconds")


def ist(ts: dt.datetime = None) -> dt.datetime:
    return (ts or now()).astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30)))


def clean(o):
    """Make numpy / pandas / NaN values JSON-safe."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (float, np.floating)):
        x = float(o)
        return None if (math.isnan(x) or math.isinf(x)) else x
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if hasattr(o, "isoformat"):
        return o.isoformat()
    return o


def dumps(o) -> str:
    return json.dumps(clean(o), sort_keys=True, separators=(",", ":"), default=str)


# ------------------------------------------------------------------ settings (runtime configuration)
DEFAULT_SETTINGS = {
    "four_eyes": True,                    # approvals must come from a different user than the requester
    "ip_whitelist_enabled": False,        # optional, admin controlled; loopback is always allowed
    "session_idle_minutes": 30,
    "session_absolute_hours": 12,
    "access_token_minutes": 15,
    "lockout_threshold": 5,
    "lockout_minutes": 15,
    "rate_limit_login_per_min": 10,
    "rate_limit_api_per_min": 600,
    "dq_min_score": 80.0,                 # data quality gate threshold
    "dq_max_staleness_days": 3,           # business days, relative to the trading day being executed
    "auto_execution_enabled": False,      # no scheduler ever submits orders unless this is approved + enabled
    "live_trading_enabled": False,        # no live broker adapter exists in this build
    "high_value_order_rs": 200000.0,      # orders above this need an approval
    "max_cost_bps": 60.0,                 # execution guardrail: total round-trip cost
    "max_participation": 0.10,            # execution guardrail: share of bar volume per child order
    "impact_coef": 0.7,                   # square-root impact coefficient
    "cost_model": {                       # Indian equity charges (configure to your broker's schedule)
        "brokerage_pct": 0.03, "brokerage_cap_rs": 20.0,
        "stt_intraday_sell_pct": 0.025, "stt_delivery_pct": 0.1,
        "exchange_pct": 0.00297, "sebi_per_crore": 10.0,
        "stamp_intraday_buy_pct": 0.003, "stamp_delivery_buy_pct": 0.015, "gst_pct": 18.0},
    "backup_keep": 14,
    "google_client_id": "",               # OAuth client ID for "Sign in with Google" (secret lives in the vault)
}

CRITICAL_SETTINGS = {"four_eyes", "auto_execution_enabled", "live_trading_enabled", "dq_min_score", "high_value_order_rs",
                     "max_cost_bps", "ip_whitelist_enabled"}
