"""
config.py - QuantBook-Bot Configuration Module
Centralized settings for exchange parameters, timeframes, indicators, 
and system file paths.
"""

from pathlib import Path

# ==========================================
# 1. FILE SYSTEM PATHS
# ==========================================
BASE_DIR = Path(__file__).resolve().parent
SRC_DIR = BASE_DIR / "src"
LOGS_DIR = BASE_DIR / "logs"
TESTS_DIR = BASE_DIR / "tests"

# Ensure runtime directories exist
LOGS_DIR.mkdir(exist_ok=True)

# ==========================================
# 2. EXCHANGE & PAIR SETTINGS
# ==========================================
EXCHANGE_ID = "binance"  # Default exchange (compatible with ccxt.pro L2 WS)
SYMBOL = "BTC/USDT"    # Default trading symbol
PAPER_TRADING = True    # True = Dry-Run / Testnet, False = Live Orders

# ==========================================
# 3. TIMEFRAME CONFIGURATION (STRICTLY >= 5M)
# ==========================================
TIMEFRAMES = {
    "MACRO": "4h",          # 4H: Macro Regime & Core Fib Retracements
    "SHIFT": "30m",         # 30M: Early Shift Detection & S&R Clusters
    "ALERT_CHECK": "5m",     # 5M: Mid-trade counter-divergence scan (min 5m)
}

# ==========================================
# 4. HYBRID TREND & FIBONACCI CONFIG
# ==========================================
TREND_CONFIG = {
    "EMA_PERIOD": 99,       # EMA 99 for 4H macro and 30M shift checks
    "FIB_RETRACEMENT_LEVELS": [0.382, 0.50, 0.618], # Golden pocket bounds
}

# Support & Resistance Clustering
SR_CONFIG = {
    "DISTANCE_PEAKS": 5,      # Min candle separation between peaks
    "PROXIMITY_PCT": 0.015,    # 1.5% cluster threshold for grouping S&R zones
    "MIN_TOUCHES": 3,          # Minimum rejections required to form a valid zone
}

# RSI & Divergence Settings
RSI_CONFIG = {
    "PERIOD": 14,
    "BULL_EXTREME": 30,       # Oversold threshold
    "BEAR_EXTREME": 70,       # Overbought threshold
    "LOOKBACK_BARS": 30,      # Lookback window for divergence detection
}

# ==========================================
# 5. LEVEL 3 L2 ORDER BOOK MICROSTRUCTURE
# ==========================================
ORDERBOOK_CONFIG = {
    "DEPTH_LIMIT": 20,         # Top L2 levels to calculate OBI and average volume
    "OBI_BULL_THRESH": 0.35,   # Bullish threshold (+0.35)
    "OBI_BEAR_THRESH": -0.35,  # Bearish threshold (-0.35)
    "WALL_MULTIPLIER": 5.0,    # Wall volume threshold (>= 5x top 20 average)
    "SPOOF_FILTER_SEC": 3.0,   # Minimum seconds a wall must persist before entry
}

# ==========================================
# 6. RISK MANAGEMENT & POSITION SIZING
# ==========================================
RISK_CONFIG = {
    "RISK_PER_TRADE_PCT": 0.01, # 1.0% account equity risk per trade
    "MIN_RRR": 2.0,             # Minimum 1:2 Risk-to-Reward Ratio required
    "MAX_OPEN_TRADES": 2,       # Max concurrent open positions
    "ATR_BUFFER_MULT": 1.5,     # ATR multiplier for SL placement buffer outside S&R
}