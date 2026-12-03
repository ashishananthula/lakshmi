"""AstraQuant X 2026 - AI-Powered Algorithmic Trading Platform for the Indian Stock Market (PS16).

Modules
  config      paths, capital, cost assumptions
  data        NSE daily OHLCV panel + AI model scores (read-only source data)
  features    returns, volatility, RSI, MACD, momentum, volume features
  regime      Statistical Jump Model + HMM market-regime detectors
  strategies  MomentumMA200 (portfolio model) and AIGapShort (LightGBM + DL + RL intraday model)
  risk        cost model, volatility targeting, regime scaling, limits, stress tests
  backtest    vectorised backtester + performance metrics
  paper       paper-trading broker and day-by-day replay
"""
__version__ = "1.0.0"
