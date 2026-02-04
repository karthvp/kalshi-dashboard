"""
Flask API Server for Live Strategy Visualization
Connects to Kalshi API and serves market data + strategy signals
"""
import sys
import os

# Get absolute path to project root (parent of server directory)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Add parent directory to path for imports
sys.path.insert(0, PROJECT_ROOT)

from flask import Flask, jsonify, send_from_directory, request
from flask_cors import CORS
from functools import lru_cache
import time

from backtester.kalshi_api import KalshiClient, transform_to_ohlcv, transform_market_data

app = Flask(__name__, static_folder=PROJECT_ROOT)
CORS(app)

# Initialize Kalshi API client
api = None

def get_api():
    """Lazy initialization of API client."""
    global api
    if api is None:
        try:
            api = KalshiClient()
            print("[Server] Kalshi API client initialized")
        except Exception as e:
            print(f"[Server] Failed to initialize Kalshi API: {e}")
    return api


# Cache market list for 5 minutes
_markets_cache = {'data': None, 'timestamp': 0}
CACHE_TTL = 300  # 5 minutes

def get_cached_markets():
    """Get markets with caching. Filters inactive markets and provides fallback."""
    now = time.time()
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
                    print(f"[Server] Error fetching series {series}: {e}")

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
                print(f"[Server] Error fetching general markets: {e}")

            print(f"[Server] Found {len(active_markets)} active markets with prices")

        # Fallback to demo data if no active markets found
        if not active_markets:
            print("[Server] No active markets from API, using demo data")
            active_markets = get_demo_markets()

        _markets_cache['data'] = active_markets
        _markets_cache['timestamp'] = now
        print(f"[Server] Cached {len(_markets_cache['data'])} markets")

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
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/market/<ticker>')
def api_get_market(ticker):
    """Get market details and recent price history."""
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
            print(f"[Server] No history for {ticker}, generating demo data")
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
        return jsonify({'success': False, 'error': str(e)}), 500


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
def api_get_signals(ticker, strategy_id):
    """Generate strategy signals for a market."""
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
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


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

@app.route('/api/health')
def health_check():
    client = get_api()
    return jsonify({
        'status': 'ok',
        'api_connected': client is not None and client.private_key is not None,
        'timestamp': time.time()
    })


if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 3000))
    print(f"[Server] Starting Flask server on port {port}...")
    print("[Server] API endpoints:")
    print("  GET /api/markets - List active markets")
    print("  GET /api/market/<ticker> - Market details + history")
    print("  GET /api/signals/<ticker>/<strategy> - Strategy signals")
    print("  GET /api/health - Health check")
    app.run(host='0.0.0.0', port=port, debug=True)
