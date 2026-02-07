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
import json
import base64
from urllib.request import urlopen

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
    from server.database import init_schema, test_connection, is_configured as db_configured, get_database_size, configure_retention, archive_old_signals
    from server.data_collector import DataCollector, get_price_history, get_ohlcv_candles, get_market_stats, get_outcomes_data, get_latest_price, get_latest_prices, get_historical_signals, get_strategy_performance, get_dashboard_summary, get_recent_trades, get_cached_settlements, cache_settlement, get_unsettled_tickers
    from server.notifications import TelegramNotifier
    from server.alert_manager import AlertManager, MarketScanner
    from server.paper_trader import PaperTrader
    from server.optimizer import StrategyOptimizer
    from server.correlation import CorrelationAnalyzer
    from server.ensemble import EnsembleScorer
    from server.external_data import NewsFeed, SentimentScorer, _sentiment_scorer_instance
    import server.external_data as external_data_module
except ImportError:
    # Handle relative imports when running directly
    from database import init_schema, test_connection, is_configured as db_configured, get_database_size, configure_retention, archive_old_signals
    from data_collector import DataCollector, get_price_history, get_ohlcv_candles, get_market_stats, get_outcomes_data, get_latest_price, get_latest_prices, get_historical_signals, get_strategy_performance, get_dashboard_summary, get_recent_trades, get_cached_settlements, cache_settlement, get_unsettled_tickers
    from notifications import TelegramNotifier
    from alert_manager import AlertManager, MarketScanner
    from paper_trader import PaperTrader
    from optimizer import StrategyOptimizer
    from correlation import CorrelationAnalyzer
    from ensemble import EnsembleScorer
    from external_data import NewsFeed, SentimentScorer, _sentiment_scorer_instance
    import external_data as external_data_module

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
    """Validate ticker format - alphanumeric with hyphens/underscores/dots, max 100 chars."""
    if not ticker or len(ticker) > 100:
        return False
    return ticker.replace('-', '').replace('_', '').replace('.', '').isalnum()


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
    if strategy_id in valid_strategies:
        return True
    if strategy_id.startswith('community-') and strategy_id.replace('-', '').isalnum():
        return True
    return strategy_id.replace('-', '').isalnum()


def rate_limit(limit_string):
    """Decorator to apply rate limiting if available."""
    def decorator(f):
        if limiter:
            return limiter.limit(limit_string)(f)
        return f
    return decorator

# ============================================
# Google Authentication
# ============================================

GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')
ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')

# Cache Google's public keys (refresh every hour)
_google_certs_cache = {'keys': None, 'timestamp': 0}
_CERTS_TTL = 3600


def _base64url_decode(s):
    """Decode base64url-encoded string."""
    s += '=' * (4 - len(s) % 4)
    return base64.urlsafe_b64decode(s)


def _fetch_google_certs():
    """Fetch and cache Google's public JWK keys."""
    now = time.time()
    if _google_certs_cache['keys'] and (now - _google_certs_cache['timestamp']) < _CERTS_TTL:
        return _google_certs_cache['keys']
    try:
        resp = urlopen('https://www.googleapis.com/oauth2/v3/certs', timeout=5)
        data = json.loads(resp.read())
        _google_certs_cache['keys'] = {k['kid']: k for k in data.get('keys', [])}
        _google_certs_cache['timestamp'] = time.time()
        return _google_certs_cache['keys']
    except Exception as e:
        logger.error(f"[Auth] Failed to fetch Google certs: {e}")
        return _google_certs_cache['keys'] or {}


def _rsa_pubkey_from_jwk(jwk):
    """Build RSA public key from JWK using cryptography library."""
    try:
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
        from cryptography.hazmat.backends import default_backend
        n_bytes = _base64url_decode(jwk['n'])
        e_bytes = _base64url_decode(jwk['e'])
        n = int.from_bytes(n_bytes, 'big')
        e = int.from_bytes(e_bytes, 'big')
        return RSAPublicNumbers(e, n).public_key(default_backend())
    except ImportError:
        return None


def verify_google_token(token):
    """
    Verify a Google ID token JWT.
    Returns dict with {email, name, sub, picture} on success, None on failure.
    """
    if not GOOGLE_CLIENT_ID or not token:
        return None
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return None

        # Decode header to get kid
        header = json.loads(_base64url_decode(parts[0]))
        kid = header.get('kid')
        if not kid:
            return None

        # Decode payload
        payload = json.loads(_base64url_decode(parts[1]))

        # Check expiry
        if payload.get('exp', 0) < time.time():
            return None

        # Check issuer
        if payload.get('iss') not in ('accounts.google.com', 'https://accounts.google.com'):
            return None

        # Check audience
        if payload.get('aud') != GOOGLE_CLIENT_ID:
            return None

        # Verify signature using Google's public keys
        certs = _fetch_google_certs()
        jwk = certs.get(kid)
        if not jwk:
            return None

        pubkey = _rsa_pubkey_from_jwk(jwk)
        if pubkey:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import padding
            message = (parts[0] + '.' + parts[1]).encode('utf-8')
            signature = _base64url_decode(parts[2])
            try:
                pubkey.verify(signature, message, padding.PKCS1v15(), hashes.SHA256())
            except Exception:
                return None

        return {
            'email': payload.get('email', ''),
            'name': payload.get('name', ''),
            'sub': payload.get('sub', ''),
            'picture': payload.get('picture', '')
        }
    except Exception as e:
        logger.error(f"[Auth] Token verification error: {e}")
        return None


def get_auth_user():
    """
    Extract authenticated user from Authorization header.
    Returns user_id (email) or 'default' if no valid token.
    """
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        token = auth_header[7:]
        user_info = verify_google_token(token)
        if user_info and user_info.get('email'):
            return user_info['email']
    return 'default'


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

# New service instances
paper_trader = PaperTrader(position_size=100.0, initial_cash=10000.0)
strategy_optimizer = StrategyOptimizer()
correlation_analyzer = CorrelationAnalyzer()
ensemble_scorer = EnsembleScorer()
news_feed = NewsFeed(poll_interval=600)
sentiment_scorer = SentimentScorer(news_feed)
external_data_module._sentiment_scorer_instance = sentiment_scorer

# Wire paper trader into alert manager
alert_manager.paper_trader = paper_trader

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
            # Fetch ALL open markets using cursor-based pagination
            try:
                all_raw = client.get_all_markets(status='open', max_pages=10)
                for m in all_raw:
                    ticker = m.get('ticker', '')
                    if ticker not in seen_tickers:
                        transformed = transform_market_data(m)
                        if transformed.get('yesPrice', 0) > 0:
                            active_markets.append(transformed)
                            seen_tickers.add(ticker)
            except Exception as e:
                logger.error(f"[Server] Error fetching all markets: {e}")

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
            'yesAsk': 0.74,
            'noAsk': 0.30,
            'lastPrice': 0.72,
            'spread': 2,
            'volume': 45000,
            'openInterest': 12000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 12 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.40,
            'noAsk': 0.64,
            'lastPrice': 0.38,
            'spread': 2,
            'volume': 78000,
            'openInterest': 25000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 48 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.27,
            'noAsk': 0.77,
            'lastPrice': 0.25,
            'spread': 2,
            'volume': 120000,
            'openInterest': 45000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 168 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.57,
            'noAsk': 0.47,
            'lastPrice': 0.55,
            'spread': 2,
            'volume': 34000,
            'openInterest': 8500,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 6 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.47,
            'noAsk': 0.57,
            'lastPrice': 0.45,
            'spread': 2,
            'volume': 156000,
            'openInterest': 48000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 720 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.50,
            'noAsk': 0.54,
            'lastPrice': 0.48,
            'spread': 2,
            'volume': 162000,
            'openInterest': 52000,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 720 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.09,
            'noAsk': 0.95,
            'lastPrice': 0.07,
            'spread': 2,
            'volume': 28000,
            'openInterest': 8500,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 720 * 3600)),
            'status': 'open',
            'webUrl': None,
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
            'yesAsk': 0.84,
            'noAsk': 0.20,
            'lastPrice': 0.82,
            'spread': 2,
            'volume': 8500,
            'openInterest': 2100,
            'expiresAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 18 * 3600)),
            'status': 'open',
            'webUrl': None,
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
    Generate trading signals using backtester strategy classes (single source of truth).
    Traditional strategies delegate to backtester/strategies/ classes.
    Binary strategies delegate to server/binary_strategies.py.
    """
    import numpy as np

    if not ohlcv or len(ohlcv) < 10:
        return {
            'signals': [],
            'current_signal': 'HOLD',
            'position': None,
            'metrics': {}
        }

    signals = []
    position = None
    entry_price = None

    # Binary market strategies use dedicated module
    if strategy_id in ('probability-mispricing', 'time-decay', 'overreaction-reversion', 'spread-liquidity'):
        try:
            from server.binary_strategies import BINARY_STRATEGIES
        except ImportError:
            from binary_strategies import BINARY_STRATEGIES

        closes = [c['close'] for c in ohlcv]
        volumes = [c.get('volume', 1000) for c in ohlcv]
        times = [c.get('date', '') for c in ohlcv]

        if strategy_id in BINARY_STRATEGIES:
            binary_signals = BINARY_STRATEGIES[strategy_id](closes, times, volumes)
            for bs in binary_signals:
                idx = times.index(bs['time']) if bs['time'] in times else len(closes) - 1
                signals.append({
                    'index': idx, 'time': bs['time'],
                    'type': bs['type'], 'price': bs['price'],
                    'reason': bs['reason']
                })
                if bs['type'] == 'BUY':
                    position = 'long'
                    entry_price = bs['price']
                elif bs['type'] == 'SELL':
                    position = None

    else:
        # Traditional strategies — delegate to backtester strategy classes
        try:
            from backtester.strategies import STRATEGY_MAP, Signal, Trade
            has_backtester = True
        except ImportError:
            STRATEGY_MAP = {}
            Signal = None
            Trade = None
            has_backtester = False

        strategy_cls = STRATEGY_MAP.get(strategy_id)

        if strategy_cls and has_backtester:
            # Try to use optimized params if available
            opt_params = None
            try:
                opt = strategy_optimizer.get_optimized_params(strategy_id)
                if opt:
                    opt_params = opt.get('params')
            except Exception:
                pass
            strategy = strategy_cls(params=opt_params) if opt_params else strategy_cls()
            active_trade = None

            for i in range(len(ohlcv)):
                candle = ohlcv[i]
                history = ohlcv[:i]

                if len(history) < 20:
                    continue

                # Check exit first if we have a position
                if active_trade and position == 'long':
                    should_exit, exit_reason = strategy.get_exit_signal(
                        candle, active_trade, history
                    )
                    if should_exit:
                        signals.append({
                            'index': i, 'time': candle['date'],
                            'type': 'SELL', 'price': float(candle['close']),
                            'reason': exit_reason or f'{strategy.name} exit'
                        })
                        position = None
                        active_trade = None
                        continue

                # Generate entry/exit signal
                signal = strategy.generate_signal(candle, history)

                if signal == Signal.BUY and position != 'long':
                    signals.append({
                        'index': i, 'time': candle['date'],
                        'type': 'BUY', 'price': float(candle['close']),
                        'reason': f'{strategy.name} entry'
                    })
                    position = 'long'
                    entry_price = float(candle['close'])
                    active_trade = Trade(
                        entry_time=candle['date'],
                        entry_price=candle['close'],
                        direction='long', quantity=1
                    )

                elif signal == Signal.SELL and position == 'long':
                    signals.append({
                        'index': i, 'time': candle['date'],
                        'type': 'SELL', 'price': float(candle['close']),
                        'reason': f'{strategy.name} exit'
                    })
                    position = None
                    active_trade = None

        else:
            # Fallback for unknown strategies: SMA crossover
            closes = np.array([c['close'] for c in ohlcv])
            if len(closes) > 20:
                sma5 = np.convolve(closes, np.ones(5)/5, mode='valid')
                sma20 = np.convolve(closes, np.ones(20)/20, mode='valid')
                min_len = min(len(sma5), len(sma20))
                offset = len(closes) - min_len

                for i in range(1, min_len):
                    idx = i + offset
                    if sma5[i] > sma20[i] and sma5[i-1] <= sma20[i-1] and position != 'long':
                        signals.append({
                            'index': idx, 'time': ohlcv[idx]['date'],
                            'type': 'BUY', 'price': float(closes[idx]),
                            'reason': 'SMA crossover'
                        })
                        position = 'long'
                        entry_price = float(closes[idx])
                    elif sma5[i] < sma20[i] and sma5[i-1] >= sma20[i-1] and position == 'long':
                        signals.append({
                            'index': idx, 'time': ohlcv[idx]['date'],
                            'type': 'SELL', 'price': float(closes[idx]),
                            'reason': 'SMA crossover'
                        })
                        position = None

    # Determine current signal
    current_signal = 'HOLD'
    if signals:
        last_signal = signals[-1]
        current_signal = 'LONG' if last_signal['type'] == 'BUY' else 'FLAT'

    # Calculate metrics
    closes_arr = np.array([c['close'] for c in ohlcv])
    current_price = float(closes_arr[-1]) if len(closes_arr) > 0 else 0
    unrealized_pnl = 0
    if position == 'long' and entry_price:
        unrealized_pnl = (current_price - entry_price) * 100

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
    1. Kalshi API result field for definitively settled markets (yes=$1, no=$0)
    2. TimescaleDB price_history for latest price (unrealized P&L)
    3. Mark status: settled (definitive), active (unrealized), or expired
    """
    if not outcomes:
        return outcomes

    # Collect unique tickers
    tickers = list(set(o['ticker'] for o in outcomes if o.get('ticker')))

    # Step 1: Batch fetch latest prices from TimescaleDB (single query, fast)
    latest_prices = get_latest_prices(tickers)

    # Step 2: Check cached settlements from DB first (no API calls needed)
    cached_settlements = get_cached_settlements()

    # Step 3: Try Kalshi API only for tickers without cached settlement
    settlement_data = {}
    client = get_api()

    for ticker in tickers:
        settlement = None
        status = 'active'
        pnl_type = 'unrealized'

        # Check cached settlement first (fast, no API call)
        if ticker in cached_settlements:
            cached = cached_settlements[ticker]
            if cached['result'] == 'yes':
                settlement = 1.00
            elif cached['result'] == 'no':
                settlement = 0.00
            status = 'settled'
            pnl_type = 'realized'
        elif not ticker.startswith('DEMO-') and client:
            # Try Kalshi API for definitive result
            try:
                market_data = client.get_market(ticker)
                market = market_data.get('market', {})
                result = market.get('result')

                if result == 'yes':
                    settlement = 1.00
                    status = 'settled'
                    pnl_type = 'realized'
                    # Cache for future lookups
                    cache_settlement(ticker, 'yes')
                elif result == 'no':
                    settlement = 0.00
                    status = 'settled'
                    pnl_type = 'realized'
                    cache_settlement(ticker, 'no')
                elif market.get('status') == 'closed':
                    status = 'expired'
                    if ticker in latest_prices:
                        settlement = latest_prices[ticker]
                        pnl_type = 'unrealized'
            except Exception as e:
                logger.debug(f"[Outcomes] Could not fetch market {ticker}: {e}")

        # Use TimescaleDB price for active/unresolved markets
        if settlement is None and ticker in latest_prices:
            settlement = latest_prices[ticker]
            pnl_type = 'unrealized'

        settlement_data[ticker] = {
            'settlement': settlement,
            'status': status,
            'pnl_type': pnl_type
        }

    # Step 4: Enrich each outcome with settlement and P&L
    for outcome in outcomes:
        ticker = outcome.get('ticker')
        cache_entry = settlement_data.get(ticker, {})
        settlement = cache_entry.get('settlement')
        status = cache_entry.get('status', 'unknown')
        pnl_type = cache_entry.get('pnl_type', 'unrealized')

        outcome['settlement_price'] = settlement
        outcome['status'] = status
        outcome['pnl_type'] = pnl_type  # 'realized' or 'unrealized'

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
    """Calculate aggregate stats for outcomes, separating realized and unrealized P&L."""
    valid = [o for o in outcomes if o.get('pnl') is not None]
    realized = [o for o in valid if o.get('pnl_type') == 'realized']
    unrealized = [o for o in valid if o.get('pnl_type') != 'realized']

    if not valid:
        return {
            'total_pnl': 0,
            'realized_pnl': 0,
            'unrealized_pnl': 0,
            'win_rate': 0,
            'total_alerts': len(outcomes),
            'wins': 0,
            'losses': 0,
            'settled_count': 0,
            'active_count': 0,
            'best_trade': None,
            'worst_trade': None
        }

    wins = [o for o in valid if o['pnl'] > 0]
    losses = [o for o in valid if o['pnl'] <= 0]
    total_pnl = sum(o['pnl'] for o in valid)
    realized_pnl = sum(o['pnl'] for o in realized)
    unrealized_pnl = sum(o['pnl'] for o in unrealized)
    win_rate = (len(wins) / len(valid) * 100) if valid else 0

    best = max(valid, key=lambda o: o['pnl'])
    worst = min(valid, key=lambda o: o['pnl'])

    return {
        'total_pnl': round(total_pnl, 2),
        'realized_pnl': round(realized_pnl, 2),
        'unrealized_pnl': round(unrealized_pnl, 2),
        'win_rate': round(win_rate, 1),
        'total_alerts': len(outcomes),
        'wins': len(wins),
        'losses': len(losses),
        'settled_count': len(realized),
        'active_count': len(unrealized),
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


# ============================================
# Real Performance API Routes
# ============================================

@app.route('/api/strategies/performance')
@rate_limit("30 per minute")
def api_strategies_performance():
    """Get real strategy performance computed from TimescaleDB data."""
    if not db_configured():
        return jsonify({
            'success': True,
            'strategies': [],
            'message': 'Database not configured'
        })

    try:
        strategies = get_strategy_performance()
        return jsonify({
            'success': True,
            'strategies': strategies,
            'count': len(strategies)
        })
    except Exception as e:
        logger.exception("Error fetching strategy performance")
        return jsonify({'success': False, 'error': 'Failed to fetch strategy performance'}), 500


@app.route('/api/dashboard/summary')
@rate_limit("30 per minute")
def api_dashboard_summary():
    """Get real dashboard summary metrics from DB data."""
    if not db_configured():
        return jsonify({
            'success': True,
            'summary': {
                'totalPnL': 0, 'winRate': 0, 'totalTrades': 0,
                'bestStrategy': '-', 'activeStrategies': 0
            },
            'message': 'Database not configured'
        })

    try:
        summary = get_dashboard_summary()
        return jsonify({
            'success': True,
            'summary': summary
        })
    except Exception as e:
        logger.exception("Error fetching dashboard summary")
        return jsonify({'success': False, 'error': 'Failed to fetch dashboard summary'}), 500


@app.route('/api/trades/recent')
@rate_limit("30 per minute")
def api_recent_trades():
    """Get recent trades with real P&L data."""
    if not db_configured():
        return jsonify({
            'success': True,
            'trades': [],
            'message': 'Database not configured'
        })

    try:
        limit = validate_limit(request.args.get('limit', 20, type=int), max_val=100, default=20)
        trades = get_recent_trades(limit)
        return jsonify({
            'success': True,
            'trades': trades,
            'count': len(trades)
        })
    except Exception as e:
        logger.exception("Error fetching recent trades")
        return jsonify({'success': False, 'error': 'Failed to fetch recent trades'}), 500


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
        table_sizes = get_database_size()
        return jsonify({
            'success': True,
            'stats': stats,
            'tables': table_sizes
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
    data_collector.paper_trader = paper_trader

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

    # Start news feed polling
    news_feed.start()
    logger.info("[Server] News feed polling started")

    services_started = True


# ============================================
# Ensemble / Consensus API Routes (Enhancement #1)
# ============================================

@app.route('/api/signals/consensus/<ticker>')
@rate_limit("30 per minute")
def api_consensus_signals(ticker):
    """Get ensemble consensus analysis for a market."""
    if not validate_ticker(ticker):
        return jsonify({'success': False, 'error': 'Invalid ticker format'}), 400

    try:
        ohlcv = _get_market_ohlcv(ticker)
        if not ohlcv or len(ohlcv) < 20:
            return jsonify({'success': True, 'consensus': {'direction': 'HOLD', 'consensus_score': 0}})

        # Run all strategies
        all_strategies = [
            'vwap-reversion', 'rsi-divergence', 'momentum-breakout', 'volume-spike',
            'mean-reversion-bands', 'trend-following-ema', 'probability-mispricing',
            'time-decay', 'overreaction-reversion', 'spread-liquidity'
        ]
        strategy_results = {}
        for sid in all_strategies:
            try:
                result = generate_strategy_signals(sid, ohlcv)
                if result.get('signals'):
                    strategy_results[sid] = result
            except Exception:
                continue

        consensus = ensemble_scorer.score_market(ticker, strategy_results)
        return jsonify({'success': True, 'consensus': consensus})
    except Exception as e:
        logger.exception(f"Error generating consensus for {ticker}")
        return jsonify({'success': False, 'error': 'Failed to generate consensus'}), 500


# ============================================
# Paper Trading API Routes (Enhancement #2)
# ============================================

@app.route('/api/paper/positions')
@rate_limit("30 per minute")
def api_paper_positions():
    """Get open paper trading positions."""
    positions = paper_trader.get_open_positions()
    # Serialize datetime and decimal objects
    for p in positions:
        for key in ('entry_time',):
            if p.get(key) and hasattr(p[key], 'isoformat'):
                p[key] = p[key].isoformat()
        for key in ('entry_price', 'quantity'):
            if p.get(key) is not None:
                p[key] = float(p[key])
    return jsonify({'success': True, 'positions': positions, 'count': len(positions)})


@app.route('/api/paper/trades')
@rate_limit("30 per minute")
def api_paper_trades():
    """Get closed paper trades."""
    limit = validate_limit(request.args.get('limit', 50, type=int), max_val=200)
    trades = paper_trader.get_closed_trades(limit)
    # Serialize datetime objects
    for t in trades:
        for key in ('entry_time', 'exit_time'):
            if t.get(key) and hasattr(t[key], 'isoformat'):
                t[key] = t[key].isoformat()
        for key in ('entry_price', 'exit_price', 'quantity', 'pnl'):
            if t.get(key) is not None:
                t[key] = float(t[key])
    return jsonify({'success': True, 'trades': trades, 'count': len(trades)})


@app.route('/api/paper/summary')
@rate_limit("30 per minute")
def api_paper_summary():
    """Get paper portfolio summary."""
    summary = paper_trader.get_portfolio_summary()
    return jsonify({'success': True, 'summary': summary})


@app.route('/api/paper/trade', methods=['POST'])
@rate_limit("30 per minute")
def api_paper_trade():
    """Place a manual paper trade."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    ticker = request.json.get('ticker')
    direction = request.json.get('direction')  # 'yes' or 'no'
    quantity = request.json.get('quantity')

    if not ticker or not direction:
        return jsonify({'success': False, 'error': 'ticker and direction are required'}), 400

    qty = float(quantity) if quantity else None
    result = paper_trader.place_trade(ticker, direction, qty)
    status_code = 200 if result.get('success') else 400
    return jsonify(result), status_code


@app.route('/api/paper/close', methods=['POST'])
@rate_limit("30 per minute")
def api_paper_close_trade():
    """Close a paper trade by ID."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    trade_id = request.json.get('trade_id')
    if not trade_id:
        return jsonify({'success': False, 'error': 'trade_id is required'}), 400

    result = paper_trader.close_trade(int(trade_id))
    status_code = 200 if result.get('success') else 400
    return jsonify(result), status_code


@app.route('/api/paper/reset', methods=['POST'])
@rate_limit("5 per minute")
def api_paper_reset():
    """Reset paper portfolio."""
    success = paper_trader.reset()
    return jsonify({'success': success})


# ============================================
# Strategy Optimization API Routes (Enhancement #3)
# ============================================

@app.route('/api/strategies/<strategy_id>/optimized-params')
@rate_limit("30 per minute")
def api_get_optimized_params(strategy_id):
    """Get latest optimized parameters for a strategy."""
    if not validate_strategy_id(strategy_id):
        return jsonify({'success': False, 'error': 'Invalid strategy ID'}), 400
    result = strategy_optimizer.get_optimized_params(strategy_id)
    return jsonify({'success': True, 'optimized': result})


@app.route('/api/strategies/<strategy_id>/optimize', methods=['POST'])
@rate_limit("5 per minute")
def api_optimize_strategy(strategy_id):
    """Run parameter optimization for a strategy."""
    if not validate_strategy_id(strategy_id):
        return jsonify({'success': False, 'error': 'Invalid strategy ID'}), 400

    # Get market data
    ticker = request.json.get('ticker') if request.is_json else None
    if ticker:
        ohlcv = _get_market_ohlcv(ticker)
    else:
        # Use first available market with enough data
        markets = get_cached_markets()
        ohlcv = []
        for m in markets[:10]:
            t = m.get('ticker') or m.get('id')
            ohlcv = _get_market_ohlcv(t)
            if ohlcv and len(ohlcv) >= 30:
                break

    if not ohlcv or len(ohlcv) < 30:
        return jsonify({'success': False, 'error': 'Insufficient market data for optimization'}), 400

    result = strategy_optimizer.optimize(strategy_id, ohlcv)
    return jsonify({'success': True, 'optimization': result})


# ============================================
# Correlation API Routes (Enhancement #4)
# ============================================

@app.route('/api/correlations')
@rate_limit("10 per minute")
def api_correlations():
    """Get pairwise correlation matrix and clusters."""
    hours = validate_limit(request.args.get('hours', 168, type=int), max_val=720, default=168)
    data = correlation_analyzer.compute_correlations(hours)
    clusters = correlation_analyzer.get_clusters()
    return jsonify({'success': True, 'correlations': data, 'clusters': clusters})


@app.route('/api/correlations/divergences')
@rate_limit("10 per minute")
def api_correlation_divergences():
    """Get current divergence opportunities."""
    threshold = float(request.args.get('threshold', 0.7))
    divergences = correlation_analyzer.find_divergences(threshold)
    return jsonify({'success': True, 'divergences': divergences})


# ============================================
# Kalshi Demo API Routes
# ============================================

# In-memory demo credentials store (per user)
_demo_credentials = {}

@app.route('/api/demo/test', methods=['POST'])
@rate_limit("10 per minute")
def api_demo_test():
    """Test connection to Kalshi Demo API."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    email = request.json.get('email')
    password = request.json.get('password')

    if not email or not password:
        return jsonify({'success': False, 'error': 'Email and password required'}), 400

    try:
        import urllib.request
        import json as json_mod

        # Try to login to Kalshi demo API
        login_data = json_mod.dumps({'email': email, 'password': password}).encode('utf-8')
        req = urllib.request.Request(
            'https://demo-api.kalshi.co/trade-api/v2/login',
            data=login_data,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        resp = urllib.request.urlopen(req, timeout=10)
        result = json_mod.loads(resp.read().decode('utf-8'))

        if result.get('token'):
            return jsonify({'success': True, 'message': 'Connected successfully'})
        else:
            return jsonify({'success': False, 'error': 'Login failed - no token received'})
    except Exception as e:
        error_msg = str(e)
        if '401' in error_msg or '403' in error_msg:
            return jsonify({'success': False, 'error': 'Invalid credentials'})
        return jsonify({'success': False, 'error': f'Connection failed: {error_msg}'})


@app.route('/api/demo/credentials', methods=['PUT'])
@rate_limit("10 per minute")
def api_demo_save_credentials():
    """Save Kalshi Demo API credentials (per user, in memory)."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    user = get_auth_user()
    email = request.json.get('email')
    password = request.json.get('password')

    if not email or not password:
        return jsonify({'success': False, 'error': 'Email and password required'}), 400

    _demo_credentials[user] = {'email': email, 'password': password}
    logger.info(f"[Demo] Saved demo credentials for user {user}")
    return jsonify({'success': True})


# ============================================
# Database Management API Routes (Enhancement #5)
# ============================================

@app.route('/api/database/retention', methods=['POST'])
@rate_limit("5 per minute")
def api_set_retention():
    """Configure data retention policy."""
    if not db_configured():
        return jsonify({'success': False, 'error': 'Database not configured'}), 400
    days = request.json.get('days', 90) if request.is_json else 90
    days = max(7, min(365, int(days)))
    success = configure_retention(days)
    return jsonify({'success': success, 'retention_days': days})


@app.route('/api/database/archive-signals', methods=['POST'])
@rate_limit("5 per minute")
def api_archive_signals():
    """Archive old signals."""
    if not db_configured():
        return jsonify({'success': False, 'error': 'Database not configured'}), 400
    days = request.json.get('days', 90) if request.is_json else 90
    days = max(7, int(days))
    archived = archive_old_signals(days)
    return jsonify({'success': True, 'archived_count': archived})


# ============================================
# News & Sentiment API Routes (Enhancement #6)
# ============================================

@app.route('/api/news')
@rate_limit("30 per minute")
def api_get_news():
    """Get recent news headlines."""
    category = request.args.get('category', 'all')
    limit = validate_limit(request.args.get('limit', 20, type=int), max_val=50, default=20)
    headlines = news_feed.get_recent_news(category=category, limit=limit)
    return jsonify({'success': True, 'headlines': headlines, 'count': len(headlines),
                    'feed_status': news_feed.get_status()})


# ============================================
# Backtest API Routes (Enhancement #7)
# ============================================

@app.route('/api/backtests/run', methods=['POST'])
@rate_limit("5 per minute")
def api_run_backtest():
    """Run a backtest for a strategy on market data."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    strategy_id = request.json.get('strategy_id')
    market_id = request.json.get('market_id')

    if not strategy_id:
        return jsonify({'success': False, 'error': 'strategy_id required'}), 400

    # Get OHLCV data
    if market_id:
        ohlcv = _get_market_ohlcv(market_id)
    else:
        markets = get_cached_markets()
        ohlcv = []
        for m in markets[:10]:
            t = m.get('ticker') or m.get('id')
            ohlcv = _get_market_ohlcv(t)
            if ohlcv and len(ohlcv) >= 30:
                market_id = t
                break

    if not ohlcv or len(ohlcv) < 20:
        return jsonify({'success': False, 'error': 'Insufficient market data'}), 400

    try:
        from backtester.strategies import STRATEGY_MAP
        from backtester.backtest_engine import BacktestEngine, BacktestConfig

        strategy_cls = STRATEGY_MAP.get(strategy_id)
        if not strategy_cls:
            return jsonify({'success': False, 'error': f'Strategy {strategy_id} not found'}), 404

        config = BacktestConfig(initial_capital=10000, position_size_pct=0.1)
        engine = BacktestEngine(config)
        strategy = strategy_cls()
        result = engine.run(strategy, ohlcv, market_id or strategy_id)

        # Store in DB
        from psycopg2.extras import Json as PgJson
        from server.database import get_cursor as db_get_cursor
        try:
            with db_get_cursor() as cur:
                if cur:
                    equity_data = [{'time': p[0], 'value': p[1]} for p in result.equity_curve] if hasattr(result, 'equity_curve') else []
                    trades_data = []
                    if hasattr(result, 'trades'):
                        for t in result.trades:
                            trades_data.append({
                                'entry_time': str(t.entry_time) if hasattr(t, 'entry_time') else '',
                                'exit_time': str(t.exit_time) if hasattr(t, 'exit_time') else '',
                                'entry_price': float(t.entry_price) if hasattr(t, 'entry_price') else 0,
                                'exit_price': float(t.exit_price) if hasattr(t, 'exit_price') else 0,
                                'pnl': float(t.pnl) if hasattr(t, 'pnl') else 0,
                                'direction': t.direction if hasattr(t, 'direction') else 'long',
                            })
                    cur.execute("""
                        INSERT INTO backtest_results
                        (strategy_id, market_id, config, total_trades, win_rate, total_return,
                         sharpe_ratio, profit_factor, max_drawdown, equity_curve, trades)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING id
                    """, (
                        strategy_id, market_id, PgJson({'initial_capital': 10000}),
                        result.total_trades,
                        result.win_rate,
                        result.total_return_pct,
                        result.sharpe_ratio,
                        result.profit_factor,
                        result.max_drawdown_pct,
                        PgJson(equity_data),
                        PgJson(trades_data)
                    ))
                    backtest_id = cur.fetchone()[0]
        except Exception as e:
            logger.error(f"Error storing backtest: {e}")
            backtest_id = None

        return jsonify({
            'success': True,
            'backtest_id': backtest_id,
            'result': {
                'strategy_id': strategy_id,
                'market_id': market_id,
                'total_trades': result.total_trades,
                'win_rate': round(result.win_rate, 4),
                'total_return': round(result.total_return_pct, 4),
                'sharpe_ratio': round(result.sharpe_ratio, 4),
                'profit_factor': round(result.profit_factor, 4),
                'max_drawdown': round(result.max_drawdown_pct, 4),
            }
        })
    except ImportError:
        return jsonify({'success': False, 'error': 'Backtester module not available'}), 500
    except Exception as e:
        logger.exception("Error running backtest")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/backtests/results')
@rate_limit("30 per minute")
def api_backtest_results():
    """Get stored backtest results."""
    strategy_id = request.args.get('strategy_id')
    limit = validate_limit(request.args.get('limit', 20, type=int), max_val=100)

    if not db_configured():
        return jsonify({'success': True, 'results': []})

    from server.database import get_cursor as db_get_cursor
    with db_get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return jsonify({'success': True, 'results': []})

        if strategy_id:
            cur.execute("""
                SELECT id, strategy_id, market_id, total_trades, win_rate, total_return,
                       sharpe_ratio, profit_factor, max_drawdown, equity_curve, trades, ran_at
                FROM backtest_results WHERE strategy_id = %s
                ORDER BY ran_at DESC LIMIT %s
            """, (strategy_id, limit))
        else:
            cur.execute("""
                SELECT id, strategy_id, market_id, total_trades, win_rate, total_return,
                       sharpe_ratio, profit_factor, max_drawdown, equity_curve, trades, ran_at
                FROM backtest_results ORDER BY ran_at DESC LIMIT %s
            """, (limit,))

        rows = cur.fetchall()
        results = []
        for row in rows:
            results.append({
                'id': row['id'],
                'strategy_id': row['strategy_id'],
                'market_id': row['market_id'],
                'total_trades': row['total_trades'],
                'win_rate': float(row['win_rate']) if row['win_rate'] else 0,
                'total_return': float(row['total_return']) if row['total_return'] else 0,
                'sharpe_ratio': float(row['sharpe_ratio']) if row['sharpe_ratio'] else 0,
                'profit_factor': float(row['profit_factor']) if row['profit_factor'] else 0,
                'max_drawdown': float(row['max_drawdown']) if row['max_drawdown'] else 0,
                'equity_curve': row['equity_curve'] or [],
                'trades': row['trades'] or [],
                'ran_at': row['ran_at'].isoformat() if row['ran_at'] else None
            })

        return jsonify({'success': True, 'results': results})


@app.route('/api/backtests/compare/<strategy_id>')
@rate_limit("30 per minute")
def api_backtest_compare(strategy_id):
    """Compare backtest vs live performance for a strategy."""
    if not validate_strategy_id(strategy_id):
        return jsonify({'success': False, 'error': 'Invalid strategy ID'}), 400

    # Get backtest results
    from server.database import get_cursor as db_get_cursor
    backtest = None
    if db_configured():
        with db_get_cursor(dict_cursor=True) as cur:
            if cur:
                cur.execute("""
                    SELECT total_trades, win_rate, total_return, sharpe_ratio, profit_factor, max_drawdown
                    FROM backtest_results WHERE strategy_id = %s
                    ORDER BY ran_at DESC LIMIT 1
                """, (strategy_id,))
                row = cur.fetchone()
                if row:
                    backtest = {k: float(v) if v is not None else 0 for k, v in dict(row).items()}

    # Get live performance
    live_perf = None
    try:
        all_perf = get_strategy_performance()
        live_perf = next((s for s in all_perf if s['id'] == strategy_id), None)
    except Exception:
        pass

    return jsonify({
        'success': True,
        'strategy_id': strategy_id,
        'backtest': backtest,
        'live': live_perf
    })


# ============================================
# User Preferences API Routes (Enhancement #8)
# ============================================

@app.route('/api/preferences', methods=['GET'])
@rate_limit("30 per minute")
def api_get_preferences():
    """Get user preferences."""
    user_id = get_auth_user()

    if not db_configured():
        return jsonify({'success': True, 'preferences': _default_preferences()})

    from server.database import get_cursor as db_get_cursor
    with db_get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return jsonify({'success': True, 'preferences': _default_preferences()})

        cur.execute("SELECT * FROM user_preferences WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        if row:
            return jsonify({'success': True, 'preferences': {
                'user_id': row['user_id'],
                'min_confidence': float(row['min_confidence']) if row['min_confidence'] else 0.7,
                'enabled_strategies': row['enabled_strategies'] or [],
                'enabled_categories': row['enabled_categories'] or [],
                'watchlist': row['watchlist'] or [],
                'alert_channels': row['alert_channels'] or [],
            }})
        return jsonify({'success': True, 'preferences': _default_preferences()})


@app.route('/api/preferences', methods=['PUT'])
@rate_limit("10 per minute")
def api_update_preferences():
    """Update user preferences."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    if not db_configured():
        return jsonify({'success': False, 'error': 'Database not configured'}), 400

    data = request.json
    user_id = get_auth_user()
    min_conf = max(0.5, min(0.95, float(data.get('min_confidence', 0.7))))
    strategies = data.get('enabled_strategies', [])
    categories = data.get('enabled_categories', [])
    watchlist = data.get('watchlist', [])
    channels = data.get('alert_channels', [])

    from server.database import get_cursor as db_get_cursor
    with db_get_cursor() as cur:
        if cur is None:
            return jsonify({'success': False, 'error': 'Database error'}), 500

        cur.execute("""
            INSERT INTO user_preferences (user_id, min_confidence, enabled_strategies, enabled_categories, watchlist, alert_channels, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                min_confidence = EXCLUDED.min_confidence,
                enabled_strategies = EXCLUDED.enabled_strategies,
                enabled_categories = EXCLUDED.enabled_categories,
                watchlist = EXCLUDED.watchlist,
                alert_channels = EXCLUDED.alert_channels,
                updated_at = NOW()
        """, (user_id, min_conf, strategies, categories, watchlist, channels))

    # Apply preferences to running services
    alert_manager.set_min_confidence(min_conf)
    if strategies and market_scanner:
        market_scanner.set_strategies(strategies)

    return jsonify({'success': True, 'message': 'Preferences updated'})


def _default_preferences():
    """Return default preferences."""
    return {
        'user_id': 'default',
        'min_confidence': 0.7,
        'enabled_strategies': [
            'vwap-reversion', 'rsi-divergence', 'momentum-breakout', 'volume-spike',
            'mean-reversion-bands', 'scalping-spread', 'breakout-consolidation',
            'pairs-arbitrage', 'trend-following-ema', 'probability-mispricing',
            'time-decay', 'overreaction-reversion', 'spread-liquidity'
        ],
        'enabled_categories': [],
        'watchlist': [],
        'alert_channels': ['telegram'],
    }


# ============================================
# Enhanced Database Stats (Enhancement #5)
# ============================================

@app.route('/api/database/detailed-stats')
@rate_limit("10 per minute")
def api_detailed_database_stats():
    """Get detailed database statistics with table sizes."""
    if not db_configured():
        return jsonify({'success': False, 'error': 'Database not configured'})
    try:
        basic_stats = get_market_stats()
        table_sizes = get_database_size()
        return jsonify({
            'success': True,
            'stats': basic_stats,
            'tables': table_sizes
        })
    except Exception as e:
        logger.exception("Error fetching detailed stats")
        return jsonify({'success': False, 'error': 'Failed to fetch stats'}), 500


# ============================================
# Community Strategies API Routes
# ============================================

import requests as http_requests
import re

def _ai_parse_strategy(raw_input: str) -> dict:
    """Parse user strategy input using Anthropic Claude API."""
    if not ANTHROPIC_API_KEY:
        return {'error': 'AI processing is not configured. Set ANTHROPIC_API_KEY environment variable.'}

    if not raw_input or len(raw_input.strip()) < 20:
        return {'error': 'Strategy description must be at least 20 characters.'}
    if len(raw_input) > 5000:
        return {'error': 'Strategy description must be under 5000 characters.'}

    prompt = """Parse the following trading strategy description into a structured JSON format.
Return ONLY valid JSON with these fields:
- "name": A short, catchy strategy name (2-5 words)
- "type": One of: "momentum", "volume", "mean-reversion", "trend", "breakout", "scalping", "arbitrage"
- "description": A clear 1-3 sentence description of how the strategy works
- "preferred_categories": Array of market categories this suits (from: "Economics", "Politics", "Crypto", "Indices", "Stocks", "Weather")
- "optimal_timeframes": Array of timeframes (from: "1m", "5m", "15m", "1h", "4h", "1d")

Strategy input:
"""

    try:
        resp = http_requests.post(
            'https://api.anthropic.com/v1/messages',
            headers={
                'x-api-key': ANTHROPIC_API_KEY,
                'anthropic-version': '2023-06-01',
                'content-type': 'application/json'
            },
            json={
                'model': 'claude-sonnet-4-5-20250929',
                'max_tokens': 500,
                'messages': [{'role': 'user', 'content': prompt + raw_input}]
            },
            timeout=30
        )

        if resp.status_code != 200:
            logger.error(f"[AI] Anthropic API error {resp.status_code}: {resp.text[:200]}")
            return {'error': 'AI processing failed. Please try again.'}

        result = resp.json()
        text = result.get('content', [{}])[0].get('text', '')

        # Extract JSON from response (handle markdown code blocks)
        json_match = re.search(r'\{[\s\S]*\}', text)
        if not json_match:
            return {'error': 'AI returned an unexpected format. Please try again.'}

        parsed = json.loads(json_match.group())

        # Validate required fields
        valid_types = {'momentum', 'volume', 'mean-reversion', 'trend', 'breakout', 'scalping', 'arbitrage'}
        if not parsed.get('name') or not parsed.get('description'):
            return {'error': 'AI could not parse a valid strategy. Please add more detail.'}

        if parsed.get('type') not in valid_types:
            parsed['type'] = 'momentum'  # default fallback

        # Sanitize arrays
        valid_categories = {'Economics', 'Politics', 'Crypto', 'Indices', 'Stocks', 'Weather'}
        valid_timeframes = {'1m', '5m', '15m', '1h', '4h', '1d'}
        parsed['preferred_categories'] = [c for c in (parsed.get('preferred_categories') or []) if c in valid_categories]
        parsed['optimal_timeframes'] = [t for t in (parsed.get('optimal_timeframes') or []) if t in valid_timeframes]

        return parsed

    except http_requests.exceptions.Timeout:
        return {'error': 'AI processing timed out. Please try again.'}
    except json.JSONDecodeError:
        return {'error': 'AI returned invalid data. Please try again.'}
    except Exception as e:
        logger.error(f"[AI] Strategy parse error: {e}")
        return {'error': 'AI processing failed. Please try again.'}


@app.route('/api/strategies/community/submit', methods=['POST'])
@rate_limit("5 per minute")
def api_submit_community_strategy():
    """Submit a new community strategy parsed by AI."""
    if not request.is_json:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400

    raw_input = request.json.get('input', '').strip()
    if not raw_input:
        return jsonify({'success': False, 'error': 'Strategy description is required'}), 400

    if not db_configured():
        return jsonify({'success': False, 'error': 'Database not configured. Community strategies require a database.'}), 400

    # Parse with AI
    parsed = _ai_parse_strategy(raw_input)
    if 'error' in parsed:
        return jsonify({'success': False, 'error': parsed['error']}), 400

    # Generate strategy_id slug
    slug = re.sub(r'[^a-z0-9]+', '-', parsed['name'].lower()).strip('-')
    strategy_id = f'community-{slug}'

    # Get submitter
    submitted_by = get_auth_user()

    from server.database import get_cursor as db_get_cursor
    try:
        with db_get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return jsonify({'success': False, 'error': 'Database error'}), 500

            # Handle duplicate IDs by appending suffix
            base_id = strategy_id
            suffix = 0
            while True:
                cur.execute("SELECT 1 FROM community_strategies WHERE strategy_id = %s", (strategy_id,))
                if not cur.fetchone():
                    break
                suffix += 1
                strategy_id = f'{base_id}-{suffix}'

            cur.execute("""
                INSERT INTO community_strategies
                (strategy_id, name, type, description, preferred_categories, optimal_timeframes, submitted_by, original_input)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, strategy_id, name, type, description, preferred_categories, optimal_timeframes, submitted_by, created_at
            """, (
                strategy_id,
                parsed['name'][:200],
                parsed['type'],
                parsed['description'],
                parsed.get('preferred_categories', []),
                parsed.get('optimal_timeframes', []),
                submitted_by,
                raw_input[:5000]
            ))
            row = cur.fetchone()

        strategy = {
            'id': row['strategy_id'],
            'name': row['name'],
            'type': row['type'],
            'description': row['description'],
            'preferredCategories': row['preferred_categories'] or [],
            'optimalTimeframes': row['optimal_timeframes'] or [],
            'submittedBy': row['submitted_by'],
            'createdAt': row['created_at'].isoformat() if row['created_at'] else None,
            'isCommunity': True,
            'totalPnL': 0, 'wins': 0, 'losses': 0, 'avgPnL': 0,
            'totalTrades': 0, 'bestTrade': None, 'worstTrade': None, 'winRate': 0
        }

        return jsonify({'success': True, 'strategy': strategy})

    except Exception as e:
        logger.exception("Error submitting community strategy")
        return jsonify({'success': False, 'error': 'Failed to save strategy'}), 500


@app.route('/api/strategies/community')
@rate_limit("30 per minute")
def api_get_community_strategies():
    """Get all active community strategies."""
    if not db_configured():
        return jsonify({'success': True, 'strategies': []})

    from server.database import get_cursor as db_get_cursor
    try:
        with db_get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return jsonify({'success': True, 'strategies': []})

            cur.execute("""
                SELECT strategy_id, name, type, description, preferred_categories,
                       optimal_timeframes, submitted_by, created_at
                FROM community_strategies
                WHERE status = 'active'
                ORDER BY created_at DESC
                LIMIT 50
            """)
            rows = cur.fetchall()

        strategies = []
        for row in rows:
            strategies.append({
                'id': row['strategy_id'],
                'name': row['name'],
                'type': row['type'],
                'description': row['description'],
                'preferredCategories': row['preferred_categories'] or [],
                'optimalTimeframes': row['optimal_timeframes'] or [],
                'submittedBy': row['submitted_by'],
                'createdAt': row['created_at'].isoformat() if row['created_at'] else None,
                'isCommunity': True,
                'totalPnL': 0, 'wins': 0, 'losses': 0, 'avgPnL': 0,
                'totalTrades': 0, 'bestTrade': None, 'worstTrade': None, 'winRate': 0
            })

        return jsonify({'success': True, 'strategies': strategies, 'count': len(strategies)})

    except Exception as e:
        logger.exception("Error fetching community strategies")
        return jsonify({'success': True, 'strategies': []})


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


@app.route('/api/auth/config')
def api_auth_config():
    """Return auth configuration so frontend knows if Google Auth is available."""
    return jsonify({
        'google_client_id': GOOGLE_CLIENT_ID
    })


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
