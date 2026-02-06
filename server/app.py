"""
Flask API Server for Live Strategy Visualization
Connects to Kalshi API and serves market data + strategy signals
Includes background data collection and Telegram alerts
"""
import sys
import os
import logging
import threading

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Get absolute path to project root (parent of server directory)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Add parent directory to path for imports
sys.path.insert(0, PROJECT_ROOT)

from flask import Flask, jsonify, send_from_directory, request
from flask_cors import CORS
from functools import lru_cache
import time

# Try to import flask-limiter (optional - degrades gracefully)
try:
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address
    LIMITER_AVAILABLE = True
except ImportError:
    LIMITER_AVAILABLE = False
    logger.warning("[Server] flask-limiter not installed, rate limiting disabled")

from backtester.kalshi_api import KalshiClient, transform_to_ohlcv, transform_market_data

# Import new modules for database and alerts
try:
    from server.database import init_schema, test_connection, is_configured as db_configured
    from server.data_collector import DataCollector, get_price_history, get_ohlcv_candles, get_market_stats, get_outcomes_data, get_latest_price, get_latest_prices, get_historical_signals
    from server.notifications import TelegramNotifier
    from server.alert_manager import AlertManager, MarketScanner
except ImportError:
    # Handle relative imports when running directly
    from database import init_schema, test_connection, is_configured as db_configured
    from data_collector import DataCollector, get_price_history, get_ohlcv_candles, get_market_stats, get_outcomes_data, get_latest_price, get_latest_prices, get_historical_signals
    from notifications import TelegramNotifier
    from alert_manager import AlertManager, MarketScanner

app = Flask(__name__, static_folder=PROJECT_ROOT)
CORS(app)

# Initialize rate limiter (if available)
if LIMITER_AVAILABLE:
    limiter = Limiter(
        app=app,
        key_func=get_remote_address,
        default_limits=["100 per minute"],
        storage_uri="memory://"
    )
    logger.info("[Server] Rate limiting enabled")
else:
    limiter = None


# ============================================
# Input Validation Helpers
# ============================================

def validate_ticker(ticker: str) -> bool:
    """Validate ticker format - alphanumeric with hyphens/underscores, max 100 chars."""
    if not ticker or len(ticker) > 100:
        return False
    return ticker.replace('-', '').replace('_', '').isalnum()


def validate_limit(limit: int, max_val: int = 1000, default: int = 50) -> int:
    """Validate and bound a limit parameter."""
    try:
        return max(1, min(int(limit), max_val))
    except (ValueError, TypeError):
        return default


def validate_strategy_id(strategy_id: str) -> bool:
    """Validate strategy ID."""
    valid_strategies = {
        'vwap-reversion', 'rsi-divergence', 'momentum-breakout',
        'volume-spike', 'mean-reversion-bands', 'scalping-spread',
        'breakout-consolidation', 'pairs-arbitrage', 'trend-following-ema',
        'news-momentum', 'default'
    }
    return strategy_id in valid_strategies or strategy_id.replace('-', '').isalnum()


def rate_limit(limit_string):
    """Decorator to apply rate limiting if available."""
    def decorator(f):
        if limiter:
            return limiter.limit(limit_string)(f)
        return f
    return decorator

# ============================================
# Initialize Services
# ============================================

# Initialize database schema (if configured)
if db_configured():
    logger.info("[Server] Database configured, initializing schema...")
    init_schema()

# Initialize Telegram notifier
telegram_notifier = TelegramNotifier()

# Alert manager (handles signal processing and notifications)
alert_manager = AlertManager(telegram_notifier, min_confidence=0.7)

# These will be initialized after app starts (need get_cached_markets)
data_collector = None
market_scanner = None
services_started = False

# Initialize Kalshi API client
api = None

def get_api():
    """Lazy initialization of API client."""
    global api
    if api is None:
        try:
            api = KalshiClient()
            logger.info("[Server] Kalshi API client initialized")
        except Exception as e:
            logger.error(f"[Server] Failed to initialize Kalshi API: {e}")
    return api


# Cache market list for 5 minutes (thread-safe)
_markets_cache = {'data': None, 'timestamp': 0}
_cache_lock = threading.Lock()
CACHE_TTL = 300  # 5 minutes

def get_cached_markets():
    """Get markets with caching. Filters inactive markets and provides fallback."""
    now = time.time()

    # Check cache (thread-safe read)
    with _cache_lock:
        if _markets_cache['data'] is not None and (now - _markets_cache['timestamp']) <= CACHE_TTL:
            return _markets_cache['data']

    # Cache miss - fetch outside lock to avoid blocking
    if _markets_cache['data'] is None or (now - _markets_cache['timestamp']) > CACHE_TTL:
        client = get_api()
        active_markets = []
        seen_tickers = set()

        if client:
            # Query multiple popular series to get diverse, active markets
            # The default endpoint returns mostly inactive sports parlay markets
            popular_series = [
                'KXFED',      # Federal Reserve / interest rates
                'KXINX',      # S&P 500 index
                'KXBTC',      # Bitcoin
                'KXETH',      # Ethereum
                'KXGDP',      # GDP / Economics
                'KXCPI',      # Inflation
                'KXJOBS',     # Jobs / unemployment
                'KXPRES',     # Presidential
                'KXSENATE',   # Senate
                'KXHOUSE',    # House
            ]

            for series in popular_series:
                try:
                    result = client.get_markets(series_ticker=series, status='open', limit=20)
                    markets = result.get('markets', [])
                    for m in markets:
                        ticker = m.get('ticker', '')
                        if ticker not in seen_tickers:
                            transformed = transform_market_data(m)
                            # Only include markets with actual price data
                            if transformed.get('yesPrice', 0) > 0:
                                active_markets.append(transformed)
                                seen_tickers.add(ticker)
                except Exception as e:
                    logger.error(f"[Server] Error fetching series {series}: {e}")

            # Also try the general endpoint for any other active markets
            try:
                result = client.get_markets(status='open', limit=100)
                markets = result.get('markets', [])
                for m in markets:
                    ticker = m.get('ticker', '')
                    if ticker not in seen_tickers:
                        transformed = transform_market_data(m)
                        if transformed.get('yesPrice', 0) > 0:
                            active_markets.append(transformed)
                            seen_tickers.add(ticker)
            except Exception as e:
                logger.error(f"[Server] Error fetching general markets: {e}")

            logger.info(f"[Server] Found {len(active_markets)} active markets with prices")

        # Fallback to demo data if no active markets found
        if not active_markets:
            logger.info("[Server] No active markets from API, using demo data")
            active_markets = get_demo_markets()

        # Update cache (thread-safe)
        with _cache_lock:
            _markets_cache['data'] = active_markets
            _markets_cache['timestamp'] = time.time()
        logger.info(f"[Server] Cached {len(active_markets)} markets")

    return _markets_cache['data'] or []


def get_demo_markets():
    """Return demo market data for when API returns no active markets."""
    # Generate expiration times relative to now
    now = time.time()
    return [
        # Binary markets (unique eventTicker)
        {
            'id': 'DEMO-SP500',
            'ticker': 'DEMO-SP500',
            'title': 'S&P 500 closes above 5000',
            'category': 'Indices',
            'eventTicker': 'DEMO-SP500',
            'yesPrice': 0.72,
            'noPrice': 0.28,
            'volume': 45000,
            'openInterest': 12000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 12 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        {
            'id': 'DEMO-BTC60K',
            'ticker': 'DEMO-BTC60K',
            'title': 'Bitcoin above $60K by Friday',
            'category': 'Crypto',
            'eventTicker': 'DEMO-BTC60K',
            'yesPrice': 0.38,
            'noPrice': 0.62,
            'volume': 78000,
            'openInterest': 25000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 48 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        {
            'id': 'DEMO-FEDRATE',
            'ticker': 'DEMO-FEDRATE',
            'title': 'Fed rate cut in March',
            'category': 'Economics',
            'eventTicker': 'DEMO-FEDRATE',
            'yesPrice': 0.25,
            'noPrice': 0.75,
            'volume': 120000,
            'openInterest': 45000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 168 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        {
            'id': 'DEMO-TSLA',
            'ticker': 'DEMO-TSLA',
            'title': 'Tesla earnings beat estimates',
            'category': 'Stocks',
            'eventTicker': 'DEMO-TSLA',
            'yesPrice': 0.55,
            'noPrice': 0.45,
            'volume': 34000,
            'openInterest': 8500,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 6 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        # Multi-outcome market: Presidential Winner (3 candidates sharing same event)
        {
            'id': 'DEMO-PRES-DEM',
            'ticker': 'DEMO-PRES-DEM',
            'title': 'Democratic candidate wins presidency',
            'category': 'Politics',
            'eventTicker': 'DEMO-PRES-WINNER',
            'yesPrice': 0.45,
            'noPrice': 0.55,
            'volume': 156000,
            'openInterest': 48000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 720 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        {
            'id': 'DEMO-PRES-REP',
            'ticker': 'DEMO-PRES-REP',
            'title': 'Republican candidate wins presidency',
            'category': 'Politics',
            'eventTicker': 'DEMO-PRES-WINNER',
            'yesPrice': 0.48,
            'noPrice': 0.52,
            'volume': 162000,
            'openInterest': 52000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 720 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        {
            'id': 'DEMO-PRES-IND',
            'ticker': 'DEMO-PRES-IND',
            'title': 'Independent candidate wins presidency',
            'category': 'Politics',
            'eventTicker': 'DEMO-PRES-WINNER',
            'yesPrice': 0.07,
            'noPrice': 0.93,
            'volume': 28000,
            'openInterest': 8500,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 720 * 3600)),
            'status': 'open',
            'isDemo': True
        },
        # Binary markets continued
        {
            'id': 'DEMO-NYCTEMP',
            'ticker': 'DEMO-NYCTEMP',
            'title': 'NYC high temp above 50F tomorrow',
            'category': 'Weather',
            'eventTicker': 'DEMO-NYCTEMP',
            'yesPrice': 0.82,
            'noPrice': 0.18,
            'volume': 8500,
            'openInterest': 2100,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 18 * 3600)),
            'status': 'open',
            'isDemo': True
        }
    ]


# ============================================
# API Routes
# ============================================

@app.route('/api/markets')
@rate_limit("30 per minute")
def api_get_markets():
    """Get list of active markets from Kalshi."""
    try:
        markets = get_cached_markets()

        # Count markets per event to detect binary vs multi-outcome
        event_counts = {}
        for m in markets:
            event = m.get('eventTicker', m.get('id', ''))
            event_counts[event] = event_counts.get(event, 0) + 1

        # Add market type to each market
        for m in markets:
            event = m.get('eventTicker', m.get('id', ''))
            m['marketType'] = 'multi' if event_counts.get(event, 1) > 1 else 'binary'

        # Check if we're using demo data
        is_demo = any(m.get('isDemo', False) for m in markets)
        return jsonify({
            'success': True,
            'markets': markets,
            'count': len(markets),
            'isDemo': is_demo
        })
    except Exception as e:
        logger.exception("Error fetching markets")
        return jsonify({'success': False, 'error': 'Failed to fetch markets'}), 500


@app.route('/api/market/<ticker>')
@rate_limit("60 per minute")
def api_get_market(ticker):
    """Get market details and recent price history."""
    # Input validation
    if not validate_ticker(ticker):
        return jsonify({'success': False, 'error': 'Invalid ticker format'}), 400

    try:
        # Check if this is a demo market
        if ticker.startswith('DEMO-'):
            return get_demo_market_data(ticker)

        client = get_api()
        if not client:
            return jsonify({'success': False, 'error': 'API not available'}), 503

        # Get market details
        market_data = client.get_market(ticker)
        market = market_data.get('market', {})

        # Get price history
        history = client.get_market_history(ticker, limit=100)
        ohlcv = transform_to_ohlcv(history)

        # If no history, generate demo data for visualization
        if not ohlcv:
            logger.info(f"[Server] No history for {ticker}, generating demo data")
            ohlcv = generate_demo_ohlcv(market.get('yes_bid', 50) / 100, seed=hash(ticker))

        # Get orderbook for bid/ask
        orderbook = client.get_orderbook(ticker, depth=5)

        return jsonify({
            'success': True,
            'market': transform_market_data(market),
            'history': ohlcv,
            'orderbook': orderbook
        })
    except Exception as e:
        logger.exception(f"Error fetching market {ticker}")
        return jsonify({'success': False, 'error': 'Failed to fetch market data'}), 500


def get_demo_market_data(ticker):
    """Return demo market data with generated history."""
    demo_markets = {m['ticker']: m for m in get_demo_markets()}
    market = demo_markets.get(ticker)

    if not market:
        return jsonify({'success': False, 'error': 'Demo market not found'}), 404

    # Generate realistic OHLCV history
    base_price = market.get('yesPrice', 0.50)
    ohlcv = generate_demo_ohlcv(base_price, seed=hash(ticker))

    # Generate demo orderbook
    orderbook = {
        'yes': [
            {'price': int((base_price - 0.01) * 100), 'quantity': 500},
            {'price': int((base_price - 0.02) * 100), 'quantity': 1200},
            {'price': int((base_price - 0.03) * 100), 'quantity': 800},
        ],
        'no': [
            {'price': int((1 - base_price - 0.01) * 100), 'quantity': 600},
            {'price': int((1 - base_price - 0.02) * 100), 'quantity': 900},
            {'price': int((1 - base_price - 0.03) * 100), 'quantity': 1100},
        ]
    }

    return jsonify({
        'success': True,
        'market': market,
        'history': ohlcv,
        'orderbook': orderbook,
        'isDemo': True
    })


def generate_demo_ohlcv(base_price, periods=100, seed=None):
    """Generate realistic OHLCV demo data for charting."""
    import random
    from datetime import datetime, timedelta

    # Seed for reproducible charts per market
    if seed is not None:
        random.seed(seed)

    ohlcv = []
    price = base_price
    now = datetime.now()

    for i in range(periods, 0, -1):
        # Random walk with mean reversion
        change = random.gauss(0, 0.015)
        # Mean reversion toward base price
        reversion = (base_price - price) * 0.1
        price = max(0.05, min(0.95, price + change + reversion))

        open_price = price
        close_price = max(0.05, min(0.95, price + random.gauss(0, 0.01)))
        high_price = max(open_price, close_price) + abs(random.gauss(0, 0.005))
        low_price = min(open_price, close_price) - abs(random.gauss(0, 0.005))
        volume = int(random.uniform(500, 5000))

        timestamp = now - timedelta(minutes=i * 15)  # 15-minute candles

        ohlcv.append({
            'date': timestamp.isoformat(),
            'timestamp': int(timestamp.timestamp()),
            'open': round(open_price, 4),
            'high': round(min(0.99, high_price), 4),
            'low': round(max(0.01, low_price), 4),
            'close': round(close_price, 4),
            'volume': volume
        })

        price = close_price

    return ohlcv


@app.route('/api/signals/<ticker>/<strategy_id>')
@rate_limit("30 per minute")
def api_get_signals(ticker, strategy_id):
    """Generate strategy signals for a market."""
    # Input validation
    if not validate_ticker(ticker):
        return jsonify({'success': False, 'error': 'Invalid ticker format'}), 400
    if not validate_strategy_id(strategy_id):
        return jsonify({'success': False, 'error': 'Invalid strategy ID'}), 400

    try:
        ohlcv = []

        # Check if this is a demo market
        if ticker.startswith('DEMO-'):
            demo_markets = {m['ticker']: m for m in get_demo_markets()}
            market = demo_markets.get(ticker)
            if market:
                base_price = market.get('yesPrice', 0.50)
                ohlcv = generate_demo_ohlcv(base_price, seed=hash(ticker))
        else:
            client = get_api()
            if not client:
                return jsonify({'success': False, 'error': 'API not available'}), 503

            # Get price history
            history = client.get_market_history(ticker, limit=100)
            ohlcv = transform_to_ohlcv(history)

        if len(ohlcv) < 5:
            return jsonify({
                'success': True,
                'signals': [],
                'message': 'Insufficient price history for signals'
            })

        # Generate signals using the strategy
        signals = generate_strategy_signals(strategy_id, ohlcv)

        return jsonify({
            'success': True,
            'signals': signals['signals'],
            'currentSignal': signals['current_signal'],
            'position': signals['position'],
            'metrics': signals['metrics']
        })
    except Exception as e:
        logger.exception(f"Error generating signals for {ticker}/{strategy_id}")
        return jsonify({'success': False, 'error': 'Failed to generate signals'}), 500


def generate_strategy_signals(strategy_id: str, ohlcv: list) -> dict:
    """
    Generate trading signals based on strategy.
    Simplified signal generation for live visualization.
    """
    import numpy as np

    if not ohlcv or len(ohlcv) < 10:
        return {
            'signals': [],
            'current_signal': 'HOLD',
            'position': None,
            'metrics': {}
        }

    closes = np.array([c['close'] for c in ohlcv])
    signals = []
    position = None
    entry_price = None

    # Strategy-specific signal generation
    if strategy_id == 'vwap-reversion':
        # VWAP Mean Reversion
        vwap = np.cumsum(closes) / np.arange(1, len(closes) + 1)
        deviation = (closes - vwap) / vwap

        for i in range(20, len(closes)):
            if deviation[i] < -0.02 and position != 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'BUY',
                    'price': closes[i],
                    'reason': 'Price below VWAP'
                })
                position = 'long'
                entry_price = closes[i]
            elif deviation[i] > 0.02 and position == 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'SELL',
                    'price': closes[i],
                    'reason': 'Price above VWAP'
                })
                position = None

    elif strategy_id == 'rsi-divergence':
        # RSI Strategy
        def calculate_rsi(prices, period=14):
            deltas = np.diff(prices)
            gains = np.where(deltas > 0, deltas, 0)
            losses = np.where(deltas < 0, -deltas, 0)
            avg_gain = np.convolve(gains, np.ones(period)/period, mode='valid')
            avg_loss = np.convolve(losses, np.ones(period)/period, mode='valid')
            rs = np.divide(avg_gain, avg_loss, where=avg_loss!=0)
            return 100 - (100 / (1 + rs))

        if len(closes) > 15:
            rsi = calculate_rsi(closes)
            offset = len(closes) - len(rsi)

            for i in range(len(rsi)):
                idx = i + offset
                if rsi[i] < 30 and position != 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'BUY',
                        'price': closes[idx],
                        'reason': f'RSI oversold ({rsi[i]:.1f})'
                    })
                    position = 'long'
                    entry_price = closes[idx]
                elif rsi[i] > 70 and position == 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'SELL',
                        'price': closes[idx],
                        'reason': f'RSI overbought ({rsi[i]:.1f})'
                    })
                    position = None

    elif strategy_id == 'mean-reversion-bands':
        # Bollinger Bands
        period = 20
        if len(closes) > period:
            sma = np.convolve(closes, np.ones(period)/period, mode='valid')
            std = np.array([np.std(closes[i:i+period]) for i in range(len(closes)-period+1)])
            upper = sma + 2 * std
            lower = sma - 2 * std
            offset = len(closes) - len(sma)

            for i in range(len(sma)):
                idx = i + offset
                if closes[idx] < lower[i] and position != 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'BUY',
                        'price': closes[idx],
                        'reason': 'Price below lower band'
                    })
                    position = 'long'
                    entry_price = closes[idx]
                elif closes[idx] > upper[i] and position == 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'SELL',
                        'price': closes[idx],
                        'reason': 'Price above upper band'
                    })
                    position = None

    elif strategy_id in ['momentum-breakout', 'news-momentum']:
        # Momentum/Breakout
        lookback = 10
        for i in range(lookback, len(closes)):
            high = np.max(closes[i-lookback:i])
            low = np.min(closes[i-lookback:i])

            if closes[i] > high and position != 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'BUY',
                    'price': closes[i],
                    'reason': 'Breakout above resistance'
                })
                position = 'long'
                entry_price = closes[i]
            elif closes[i] < low and position == 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'SELL',
                    'price': closes[i],
                    'reason': 'Breakdown below support'
                })
                position = None

    elif strategy_id == 'trend-following-ema':
        # EMA Crossover
        def ema(prices, period):
            alpha = 2 / (period + 1)
            result = [prices[0]]
            for price in prices[1:]:
                result.append(alpha * price + (1 - alpha) * result[-1])
            return np.array(result)

        ema12 = ema(closes, 12)
        ema26 = ema(closes, 26)

        for i in range(27, len(closes)):
            if ema12[i] > ema26[i] and ema12[i-1] <= ema26[i-1] and position != 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'BUY',
                    'price': closes[i],
                    'reason': 'Golden cross (EMA12 > EMA26)'
                })
                position = 'long'
                entry_price = closes[i]
            elif ema12[i] < ema26[i] and ema12[i-1] >= ema26[i-1] and position == 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'SELL',
                    'price': closes[i],
                    'reason': 'Death cross (EMA12 < EMA26)'
                })
                position = None

    elif strategy_id == 'volume-spike':
        # Volume Spike Reversal - enters counter-trend when volume spikes 3x average
        volumes = np.array([c.get('volume', 1000) for c in ohlcv])
        for i in range(20, len(closes)):
            avg_vol = np.mean(volumes[i-20:i])
            vol_spike = volumes[i] > avg_vol * 3.0
            price_at_low = closes[i] < np.percentile(closes[i-20:i], 15)
            price_at_high = closes[i] > np.percentile(closes[i-20:i], 85)

            if vol_spike and price_at_low and position != 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'BUY',
                    'price': closes[i],
                    'reason': 'Volume spike at price low'
                })
                position = 'long'
                entry_price = closes[i]
            elif vol_spike and price_at_high and position == 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'SELL',
                    'price': closes[i],
                    'reason': 'Volume spike at price high'
                })
                position = None

    elif strategy_id == 'scalping-spread':
        # Scalping with RSI - uses RSI for quick scalp entries
        def calculate_rsi(prices, period=14):
            deltas = np.diff(prices)
            gains = np.where(deltas > 0, deltas, 0)
            losses = np.where(deltas < 0, -deltas, 0)
            avg_gain = np.convolve(gains, np.ones(period)/period, mode='valid')
            avg_loss = np.convolve(losses, np.ones(period)/period, mode='valid')
            rs = np.divide(avg_gain, avg_loss, where=avg_loss!=0)
            return 100 - (100 / (1 + rs))

        if len(closes) > 15:
            rsi = calculate_rsi(closes)
            offset = len(closes) - len(rsi)

            for i in range(len(rsi)):
                idx = i + offset
                if rsi[i] < 25 and position != 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'BUY',
                        'price': closes[idx],
                        'reason': f'RSI scalp entry ({rsi[i]:.1f})'
                    })
                    position = 'long'
                    entry_price = closes[idx]
                elif rsi[i] > 75 and position == 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'SELL',
                        'price': closes[idx],
                        'reason': f'RSI scalp exit ({rsi[i]:.1f})'
                    })
                    position = None

    elif strategy_id == 'breakout-consolidation':
        # Breakout Consolidation - identifies consolidation (tight range) and trades breakout
        for i in range(10, len(closes)):
            recent_high = np.max(closes[i-10:i])
            recent_low = np.min(closes[i-10:i])
            recent_range = recent_high - recent_low
            is_consolidating = recent_range / closes[i] < 0.05  # <5% range = consolidation
            breakout_up = closes[i] > recent_high * 1.02
            breakdown = closes[i] < recent_low * 0.98

            if is_consolidating and breakout_up and position != 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'BUY',
                    'price': closes[i],
                    'reason': 'Breakout from consolidation'
                })
                position = 'long'
                entry_price = closes[i]
            elif breakdown and position == 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'SELL',
                    'price': closes[i],
                    'reason': 'Breakdown from range'
                })
                position = None

    elif strategy_id == 'pairs-arbitrage':
        # Pairs Arbitrage - single-market adaptation: trade deviation from rolling mean
        for i in range(20, len(closes)):
            mean_20 = np.mean(closes[i-20:i])
            std_20 = np.std(closes[i-20:i])
            z_score = (closes[i] - mean_20) / std_20 if std_20 > 0 else 0

            if z_score < -2.0 and position != 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'BUY',
                    'price': closes[i],
                    'reason': f'Z-score oversold ({z_score:.1f})'
                })
                position = 'long'
                entry_price = closes[i]
            elif z_score > 2.0 and position == 'long':
                signals.append({
                    'index': i,
                    'time': ohlcv[i]['date'],
                    'type': 'SELL',
                    'price': closes[i],
                    'reason': f'Z-score overbought ({z_score:.1f})'
                })
                position = None

    else:
        # Default: Simple moving average crossover
        if len(closes) > 20:
            sma5 = np.convolve(closes, np.ones(5)/5, mode='valid')
            sma20 = np.convolve(closes, np.ones(20)/20, mode='valid')
            min_len = min(len(sma5), len(sma20))
            offset = len(closes) - min_len

            for i in range(1, min_len):
                idx = i + offset
                if sma5[i] > sma20[i] and sma5[i-1] <= sma20[i-1] and position != 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'BUY',
                        'price': closes[idx],
                        'reason': 'SMA crossover'
                    })
                    position = 'long'
                    entry_price = closes[idx]
                elif sma5[i] < sma20[i] and sma5[i-1] >= sma20[i-1] and position == 'long':
                    signals.append({
                        'index': idx,
                        'time': ohlcv[idx]['date'],
                        'type': 'SELL',
                        'price': closes[idx],
                        'reason': 'SMA crossover'
                    })
                    position = None

    # Determine current signal
    current_signal = 'HOLD'
    if signals:
        last_signal = signals[-1]
        if last_signal['type'] == 'BUY':
            current_signal = 'LONG'
        elif last_signal['type'] == 'SELL':
            current_signal = 'FLAT'

    # Calculate metrics
    current_price = closes[-1] if len(closes) > 0 else 0
    unrealized_pnl = 0
    if position == 'long' and entry_price:
        unrealized_pnl = (current_price - entry_price) * 100  # Per $100 position

    metrics = {
        'totalSignals': len(signals),
        'buySignals': len([s for s in signals if s['type'] == 'BUY']),
        'sellSignals': len([s for s in signals if s['type'] == 'SELL']),
        'currentPrice': current_price,
        'entryPrice': entry_price,
        'unrealizedPnL': round(unrealized_pnl, 2)
    }

    return {
        'signals': signals,
        'current_signal': current_signal,
        'position': {'side': position, 'entryPrice': entry_price} if position else None,
        'metrics': metrics
    }


# ============================================
# Alert & Scanner API Routes
# ============================================

@app.route('/api/alerts')
@rate_limit("30 per minute")
def api_get_alerts():
    """Get recent alerts."""
    limit = validate_limit(request.args.get('limit', 50, type=int), max_val=100)
    return jsonify({
        'success': True,
        'alerts': alert_manager.get_recent_alerts(limit),
        'status': alert_manager.get_status()
    })


@app.route('/api/alerts/test')
def api_test_alert():
    """Send test alert to verify Telegram setup."""
    success, message = telegram_notifier.send_test()
    return jsonify({
        'success': success,
        'message': message
    })


@app.route('/api/scanner/status')
def api_scanner_status():
    """Get scanner and collector status."""
    return jsonify({
        'success': True,
        'scanner': market_scanner.get_status() if market_scanner else {'running': False},
        'collector': data_collector.get_status() if data_collector else {'running': False},
        'alerts': alert_manager.get_status(),
        'telegram': telegram_notifier.get_status(),
        'database': {
            'configured': db_configured(),
            'connection': test_connection() if db_configured() else (False, 'Not configured')
        }
    })


@app.route('/api/scanner/start', methods=['POST'])
@rate_limit("5 per minute")
def api_start_scanner():
    """Start the background scanner."""
    global market_scanner, data_collector, services_started

    if not services_started:
        _start_services()

    if market_scanner:
        market_scanner.start()
    if data_collector:
        data_collector.start()

    return jsonify({
        'success': True,
        'scanner_running': market_scanner.running if market_scanner else False,
        'collector_running': data_collector.running if data_collector else False
    })


@app.route('/api/scanner/stop', methods=['POST'])
@rate_limit("5 per minute")
def api_stop_scanner():
    """Stop the background scanner."""
    if market_scanner:
        market_scanner.stop()
    if data_collector:
        data_collector.stop()

    return jsonify({
        'success': True,
        'scanner_running': False,
        'collector_running': False
    })


# ============================================
# Outcomes API Routes
# ============================================

def enrich_outcomes_with_settlement(outcomes):
    """
    For each outcome, determine settlement price using priority cascade:
    1. TimescaleDB price_history (fast batch lookup) for latest prices
    2. Kalshi API result field for definitively settled markets (yes/no)
    3. Mark status based on available data
    """
    if not outcomes:
        return outcomes

    # Collect unique tickers
    tickers = list(set(o['ticker'] for o in outcomes if o.get('ticker')))

    # Step 1: Batch fetch latest prices from TimescaleDB (single query)
    latest_prices = get_latest_prices(tickers)

    # Step 2: Try Kalshi API only for tickers we want definitive settlement
    settlement_cache = {}
    client = get_api()

    for ticker in tickers:
        settlement = None
        status = 'active'

        # Try Kalshi API for definitive result (skip demo tickers)
        if not ticker.startswith('DEMO-') and client:
            try:
                market_data = client.get_market(ticker)
                market = market_data.get('market', {})
                result = market.get('result')

                if result == 'yes':
                    settlement = 1.00
                    status = 'settled'
                elif result == 'no':
                    settlement = 0.00
                    status = 'settled'
                elif market.get('status') == 'closed':
                    status = 'expired'
            except Exception as e:
                logger.debug(f"[Outcomes] Could not fetch market {ticker}: {e}")

        # Use TimescaleDB price as settlement if no definitive result
        if settlement is None and ticker in latest_prices:
            settlement = latest_prices[ticker]

        settlement_cache[ticker] = {'settlement': settlement, 'status': status}

    # Step 3: Enrich each outcome with settlement and P&L
    for outcome in outcomes:
        ticker = outcome.get('ticker')
        cache_entry = settlement_cache.get(ticker, {})
        settlement = cache_entry.get('settlement')
        status = cache_entry.get('status', 'unknown')

        outcome['settlement_price'] = settlement
        outcome['status'] = status

        # Calculate P&L: (settlement - entry) * $100 for BUY, inverse for SELL
        alert_price = outcome.get('price')
        if settlement is not None and alert_price is not None:
            if outcome.get('signal_type') == 'BUY':
                outcome['pnl'] = round((settlement - alert_price) * 100, 2)
            elif outcome.get('signal_type') == 'SELL':
                outcome['pnl'] = round((alert_price - settlement) * 100, 2)
            else:
                outcome['pnl'] = None
        else:
            outcome['pnl'] = None

    return outcomes


def calculate_outcomes_summary(outcomes):
    """Calculate aggregate stats for outcomes."""
    valid = [o for o in outcomes if o.get('pnl') is not None]

    if not valid:
        return {
            'total_pnl': 0,
            'win_rate': 0,
            'total_alerts': len(outcomes),
            'wins': 0,
            'losses': 0,
            'best_trade': None,
            'worst_trade': None
        }

    wins = [o for o in valid if o['pnl'] > 0]
    losses = [o for o in valid if o['pnl'] <= 0]
    total_pnl = sum(o['pnl'] for o in valid)
    win_rate = (len(wins) / len(valid) * 100) if valid else 0

    best = max(valid, key=lambda o: o['pnl'])
    worst = min(valid, key=lambda o: o['pnl'])

    return {
        'total_pnl': round(total_pnl, 2),
        'win_rate': round(win_rate, 1),
        'total_alerts': len(outcomes),
        'wins': len(wins),
        'losses': len(losses),
        'best_trade': {
            'pnl': best['pnl'],
            'ticker': best.get('ticker'),
            'market_title': best.get('market_title')
        },
        'worst_trade': {
            'pnl': worst['pnl'],
            'ticker': worst.get('ticker'),
            'market_title': worst.get('market_title')
        }
    }


@app.route('/api/outcomes')
@rate_limit("30 per minute")
def api_get_outcomes():
    """Get outcomes data with P&L for all sent alerts."""
    if not db_configured():
        return jsonify({
            'success': True,
            'outcomes': [],
            'summary': calculate_outcomes_summary([]),
            'message': 'Database not configured. Set DATABASE_URL to track alert outcomes.'
        })

    try:
        limit = validate_limit(request.args.get('limit', 200, type=int), max_val=500, default=200)
        outcomes = get_outcomes_data(limit)

        # If signals table is empty, reconstruct from price_history
        if not outcomes:
            logger.info("[Outcomes] No signals in DB, reconstructing from price_history")
            outcomes = get_historical_signals(limit)

        outcomes = enrich_outcomes_with_settlement(outcomes)
        summary = calculate_outcomes_summary(outcomes)

        return jsonify({
            'success': True,
            'outcomes': outcomes,
            'summary': summary
        })
    except Exception as e:
        logger.exception("Error fetching outcomes data")
        return jsonify({
            'success': False,
            'error': 'Failed to fetch outcomes data'
        }), 500


@app.route('/api/database/stats')
@rate_limit("30 per minute")
def api_database_stats():
    """Get database statistics."""
    if not db_configured():
        return jsonify({
            'success': False,
            'error': 'Database not configured. Set DATABASE_URL environment variable.'
        })

    try:
        stats = get_market_stats()
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        logger.exception("Error fetching database stats")
        return jsonify({
            'success': False,
            'error': 'Failed to fetch database statistics'
        }), 500


@app.route('/api/database/history/<ticker>')
@rate_limit("30 per minute")
def api_get_history(ticker):
    """Get price history from database."""
    # Input validation
    if not validate_ticker(ticker):
        return jsonify({'success': False, 'error': 'Invalid ticker format'}), 400

    if not db_configured():
        return jsonify({
            'success': False,
            'error': 'Database not configured'
        })

    hours = validate_limit(request.args.get('hours', 24, type=int), max_val=720, default=24)
    try:
        history = get_price_history(ticker, hours)
        return jsonify({
            'success': True,
            'ticker': ticker,
            'history': history,
            'count': len(history)
        })
    except Exception as e:
        logger.exception(f"Error fetching history for {ticker}")
        return jsonify({
            'success': False,
            'error': 'Failed to fetch price history'
        }), 500


@app.route('/api/database/ohlcv/<ticker>')
@rate_limit("30 per minute")
def api_get_db_ohlcv(ticker):
    """Get OHLCV candles from database."""
    # Input validation
    if not validate_ticker(ticker):
        return jsonify({'success': False, 'error': 'Invalid ticker format'}), 400

    if not db_configured():
        return jsonify({
            'success': False,
            'error': 'Database not configured'
        })

    # Validate interval (5, 15, 30, 60, 240 minutes)
    interval = request.args.get('interval', 60, type=int)
    valid_intervals = [5, 15, 30, 60, 240]
    if interval not in valid_intervals:
        interval = 60

    limit = validate_limit(request.args.get('limit', 100, type=int), max_val=500, default=100)

    try:
        candles = get_ohlcv_candles(ticker, interval, limit)
        return jsonify({
            'success': True,
            'ticker': ticker,
            'interval_minutes': interval,
            'candles': candles,
            'count': len(candles)
        })
    except Exception as e:
        logger.exception(f"Error fetching OHLCV for {ticker}")
        return jsonify({
            'success': False,
            'error': 'Failed to fetch OHLCV candles'
        }), 500


def _get_market_ohlcv(ticker):
    """Helper to get OHLCV data for a market (used by scanner)."""
    if ticker.startswith('DEMO-'):
        demo_markets = {m['ticker']: m for m in get_demo_markets()}
        market = demo_markets.get(ticker)
        if market:
            base_price = market.get('yesPrice', 0.50)
            return generate_demo_ohlcv(base_price, seed=hash(ticker))
        return []

    # Try database first (if we have historical data)
    if db_configured():
        candles = get_ohlcv_candles(ticker, interval_minutes=15, limit=100)
        if candles and len(candles) >= 20:
            return candles

    # Fall back to API
    client = get_api()
    if not client:
        return []

    try:
        history = client.get_market_history(ticker, limit=100)
        return transform_to_ohlcv(history)
    except Exception:
        return []


def _start_services():
    """Initialize and start background services."""
    global data_collector, market_scanner, services_started

    if services_started:
        return

    # Initialize data collector
    data_collector = DataCollector(get_cached_markets, collection_interval=300)

    # Initialize market scanner
    market_scanner = MarketScanner(
        alert_manager=alert_manager,
        get_markets_func=get_cached_markets,
        generate_signals_func=generate_strategy_signals,
        get_ohlcv_func=_get_market_ohlcv,
        scan_interval=300
    )

    # Auto-start if database or telegram is configured
    if db_configured():
        data_collector.start()
        logger.info("[Server] Data collector started (database configured)")

    if telegram_notifier.enabled:
        market_scanner.start()
        logger.info("[Server] Market scanner started (Telegram configured)")

    services_started = True


# ============================================
# Static File Serving
# ============================================

@app.route('/')
def serve_index():
    return send_from_directory(PROJECT_ROOT, 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    # First try the exact path
    full_path = os.path.join(PROJECT_ROOT, path)
    if os.path.isfile(full_path):
        return send_from_directory(PROJECT_ROOT, path)

    # Try adding .html extension for clean URLs
    if not path.endswith('.html') and not '.' in path.split('/')[-1]:
        html_path = path + '.html'
        if os.path.isfile(os.path.join(PROJECT_ROOT, html_path)):
            return send_from_directory(PROJECT_ROOT, html_path)

    # Fallback to original behavior (will 404 if not found)
    return send_from_directory(PROJECT_ROOT, path)


# ============================================
# Health Check
# ============================================

@app.route('/api/explore/categories')
@rate_limit("30 per minute")
def api_explore_categories():
    """Aggregate market data by category for treemap visualization."""
    metric = request.args.get('metric', 'openInterest')  # or 'volume'

    try:
        markets = get_cached_markets()

        # Aggregate by category
        categories = {}
        for market in markets:
            cat = market.get('category', 'Other')
            if cat not in categories:
                categories[cat] = {'name': cat, 'value': 0, 'children': []}

            if metric == 'openInterest':
                value = market.get('openInterest', 0) or 0
            else:
                value = market.get('volume', 0) or 0

            categories[cat]['value'] += value
            categories[cat]['children'].append({
                'name': market.get('title', market.get('ticker', 'Unknown')),
                'value': value,
                'ticker': market.get('ticker')
            })

        # Sort children within each category by value (descending)
        for cat in categories.values():
            cat['children'].sort(key=lambda x: x['value'], reverse=True)

        # Build hierarchical structure
        children = list(categories.values())
        # Sort categories by value (descending)
        children.sort(key=lambda x: x['value'], reverse=True)

        result = {
            'name': 'All Markets',
            'children': children
        }

        # Check if we're using demo data
        is_demo = any(m.get('isDemo', False) for m in markets)

        return jsonify({
            'success': True,
            'data': result,
            'metric': metric,
            'isDemo': is_demo
        })
    except Exception as e:
        logger.exception("Error fetching explore categories")
        return jsonify({'success': False, 'error': 'Failed to fetch category data'}), 500


@app.route('/api/health')
def health_check():
    client = get_api()
    return jsonify({
        'status': 'ok',
        'api_connected': client is not None and client.private_key is not None,
        'timestamp': time.time()
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 3000))
    logger.info(f"[Server] Starting Flask server on port {port}...")
    logger.info("[Server] API endpoints:")
    logger.info("  GET /api/markets - List active markets")
    logger.info("  GET /api/market/<ticker> - Market details + history")
    logger.info("  GET /api/signals/<ticker>/<strategy> - Strategy signals")
    logger.info("  GET /api/explore/categories - Aggregated market data by category")
    logger.info("  GET /api/health - Health check")
    logger.info("  GET /api/alerts - Recent alerts")
    logger.info("  GET /api/alerts/test - Send test Telegram alert")
    logger.info("  GET /api/scanner/status - Scanner & collector status")
    logger.info("  POST /api/scanner/start - Start background services")
    logger.info("  POST /api/scanner/stop - Stop background services")
    logger.info("  GET /api/database/stats - Database statistics")
    logger.info("  GET /api/database/history/<ticker> - Price history from DB")
    logger.info("")
    logger.info("[Server] Environment variables:")
    logger.info(f"  DATABASE_URL: {'configured' if db_configured() else 'not set'}")
    logger.info(f"  TELEGRAM_BOT_TOKEN: {'configured' if telegram_notifier.enabled else 'not set'}")
    logger.info(f"  TELEGRAM_CHAT_ID: {'configured' if telegram_notifier.enabled else 'not set'}")

    # Start background services
    _start_services()

    app.run(host='0.0.0.0', port=port, debug=True)
