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
    """Get markets with caching."""
    now = time.time()
    if _markets_cache['data'] is None or (now - _markets_cache['timestamp']) > CACHE_TTL:
        client = get_api()
        if client:
            result = client.get_markets(status='open', limit=100)
            markets = result.get('markets', [])
            _markets_cache['data'] = [transform_market_data(m) for m in markets]
            _markets_cache['timestamp'] = now
            print(f"[Server] Cached {len(_markets_cache['data'])} markets")
    return _markets_cache['data'] or []


# ============================================
# API Routes
# ============================================

@app.route('/api/markets')
def api_get_markets():
    """Get list of active markets from Kalshi."""
    try:
        markets = get_cached_markets()
        return jsonify({
            'success': True,
            'markets': markets,
            'count': len(markets)
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/market/<ticker>')
def api_get_market(ticker):
    """Get market details and recent price history."""
    try:
        client = get_api()
        if not client:
            return jsonify({'success': False, 'error': 'API not available'}), 503

        # Get market details
        market_data = client.get_market(ticker)
        market = market_data.get('market', {})

        # Get price history
        history = client.get_market_history(ticker, limit=100)
        ohlcv = transform_to_ohlcv(history)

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


@app.route('/api/signals/<ticker>/<strategy_id>')
def api_get_signals(ticker, strategy_id):
    """Generate strategy signals for a market."""
    try:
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
