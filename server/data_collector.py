"""
Data Collector - Background service to capture market price snapshots.
Stores historical data for strategy backtesting and analysis.
"""
import threading
import time
from datetime import datetime
from typing import Optional

from .database import get_cursor, is_configured


class DataCollector:
    """Background collector that captures market snapshots at regular intervals."""

    def __init__(self, get_markets_func, collection_interval: int = 300):
        """
        Initialize the data collector.

        Args:
            get_markets_func: Function to fetch current markets
            collection_interval: Seconds between collections (default 5 min)
        """
        self.get_markets = get_markets_func
        self.collection_interval = collection_interval
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.last_collection: Optional[datetime] = None
        self.total_snapshots = 0
        self.errors = 0
        self.paper_trader = None  # Set externally after init

    def start(self):
        """Start background collection thread."""
        if not is_configured():
            print("[DataCollector] Database not configured, skipping start")
            return False

        if self.running:
            print("[DataCollector] Already running")
            return True

        self.running = True
        self.thread = threading.Thread(target=self._collection_loop, daemon=True)
        self.thread.start()
        print(f"[DataCollector] Started - collecting every {self.collection_interval}s")
        return True

    def stop(self):
        """Stop the collector."""
        self.running = False
        print("[DataCollector] Stopped")

    def _collection_loop(self):
        """Main collection loop."""
        # Initial delay to let server start
        time.sleep(10)

        while self.running:
            try:
                self._collect_snapshot()
            except Exception as e:
                self.errors += 1
                print(f"[DataCollector] Error: {e}")

            time.sleep(self.collection_interval)

    def _collect_snapshot(self):
        """Collect current prices for all markets."""
        markets = self.get_markets()

        if not markets:
            print("[DataCollector] No markets to collect")
            return

        with get_cursor() as cur:
            if cur is None:
                print("[DataCollector] No database connection")
                return

            now = datetime.utcnow()
            collected = 0

            for market in markets:
                ticker = market.get('id') or market.get('ticker')
                if not ticker:
                    continue

                # Upsert market metadata
                cur.execute("""
                    INSERT INTO markets (ticker, title, category, event_ticker, market_type, expiration_time, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (ticker) DO UPDATE SET
                        title = EXCLUDED.title,
                        category = EXCLUDED.category,
                        event_ticker = EXCLUDED.event_ticker,
                        market_type = EXCLUDED.market_type,
                        expiration_time = EXCLUDED.expiration_time,
                        updated_at = NOW()
                """, (
                    ticker,
                    market.get('title', ''),
                    market.get('category', ''),
                    market.get('eventTicker', ''),
                    market.get('marketType', 'binary'),
                    market.get('expiresAt')
                ))

                # Insert price snapshot
                cur.execute("""
                    INSERT INTO price_history (time, ticker, yes_price, no_price, volume, open_interest)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    now,
                    ticker,
                    market.get('yesPrice', 0),
                    market.get('noPrice', 0),
                    market.get('volume', 0),
                    market.get('openInterest', 0)
                ))

                collected += 1

            self.total_snapshots += collected
            self.last_collection = now
            print(f"[DataCollector] Collected {collected} market snapshots")

            # Update paper portfolio mark-to-market
            if self.paper_trader:
                try:
                    self.paper_trader.update_portfolio()
                except Exception as e:
                    print(f"[DataCollector] Paper portfolio update error: {e}")

    def get_status(self) -> dict:
        """Get collector status."""
        return {
            'running': self.running,
            'collection_interval': self.collection_interval,
            'last_collection': self.last_collection.isoformat() if self.last_collection else None,
            'total_snapshots': self.total_snapshots,
            'errors': self.errors,
            'database_configured': is_configured()
        }


def get_price_history(ticker: str, hours: int = 24) -> list:
    """
    Get price history for a market.

    Args:
        ticker: Market ticker
        hours: Number of hours of history to fetch

    Returns:
        List of price snapshots
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        cur.execute("""
            SELECT time, yes_price, no_price, volume, open_interest
            FROM price_history
            WHERE ticker = %s
              AND time > NOW() - INTERVAL '%s hours'
            ORDER BY time ASC
        """, (ticker, hours))

        return cur.fetchall()


def get_ohlcv_candles(ticker: str, interval_minutes: int = 60, limit: int = 100) -> list:
    """
    Generate OHLCV candles from price snapshots.

    Args:
        ticker: Market ticker
        interval_minutes: Candle interval in minutes
        limit: Maximum candles to return

    Returns:
        List of OHLCV candles
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        # Use time_bucket if available (TimescaleDB), otherwise manual bucketing
        cur.execute("""
            SELECT
                date_trunc('hour', time) +
                    (EXTRACT(minute FROM time)::int / %s * %s) * INTERVAL '1 minute' AS bucket,
                MIN(yes_price) FILTER (WHERE yes_price IS NOT NULL) AS low,
                MAX(yes_price) FILTER (WHERE yes_price IS NOT NULL) AS high,
                (array_agg(yes_price ORDER BY time ASC))[1] AS open,
                (array_agg(yes_price ORDER BY time DESC))[1] AS close,
                SUM(volume) AS volume
            FROM price_history
            WHERE ticker = %s
              AND time > NOW() - INTERVAL '%s minutes'
            GROUP BY bucket
            ORDER BY bucket DESC
            LIMIT %s
        """, (interval_minutes, interval_minutes, ticker, interval_minutes * limit, limit))

        rows = cur.fetchall()

        # Convert to OHLCV format
        candles = []
        for row in reversed(rows):  # Reverse to get chronological order
            if row['open'] is not None:
                candles.append({
                    'date': row['bucket'].isoformat() if row['bucket'] else None,
                    'open': float(row['open']),
                    'high': float(row['high']),
                    'low': float(row['low']),
                    'close': float(row['close']),
                    'volume': int(row['volume'] or 0)
                })

        return candles


def get_market_stats() -> dict:
    """Get database statistics."""
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return {'error': 'No database connection'}

        # Get counts
        cur.execute("SELECT COUNT(DISTINCT ticker) as markets FROM price_history")
        market_count = cur.fetchone()['markets']

        cur.execute("SELECT COUNT(*) as snapshots FROM price_history")
        snapshot_count = cur.fetchone()['snapshots']

        cur.execute("SELECT MIN(time) as oldest, MAX(time) as newest FROM price_history")
        time_range = cur.fetchone()

        return {
            'markets_tracked': market_count,
            'total_snapshots': snapshot_count,
            'oldest_data': time_range['oldest'].isoformat() if time_range['oldest'] else None,
            'newest_data': time_range['newest'].isoformat() if time_range['newest'] else None
        }


def get_outcomes_data(limit: int = 200) -> list:
    """
    Get all signals joined with market metadata.

    Args:
        limit: Maximum number of results to return

    Returns:
        List of dicts with signal + market info
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        cur.execute("""
            SELECT
                s.id,
                s.time,
                s.ticker,
                s.strategy_id,
                s.signal_type,
                s.price,
                s.confidence,
                s.reason,
                s.alert_sent,
                m.title AS market_title,
                m.category,
                m.expiration_time
            FROM signals s
            LEFT JOIN markets m ON s.ticker = m.ticker
            WHERE s.ticker IS NOT NULL AND s.signal_type IS NOT NULL
            ORDER BY s.time DESC
            LIMIT %s
        """, (limit,))

        rows = cur.fetchall()
        results = []
        for row in rows:
            results.append({
                'id': row['id'],
                'time': row['time'].isoformat() if row['time'] else None,
                'ticker': row['ticker'],
                'strategy_id': row['strategy_id'],
                'signal_type': row['signal_type'],
                'price': float(row['price']) if row['price'] is not None else None,
                'confidence': float(row['confidence']) if row['confidence'] is not None else None,
                'reason': row['reason'],
                'alert_sent': row.get('alert_sent', False),
                'market_title': row['market_title'],
                'category': row['category'],
                'expiration_time': row['expiration_time'].isoformat() if row.get('expiration_time') else None
            })
        return results


def get_latest_prices(tickers: list) -> dict:
    """
    Batch-fetch the most recent yes_price from price_history for multiple tickers.

    Args:
        tickers: List of market tickers

    Returns:
        Dict of {ticker: latest_yes_price}
    """
    if not tickers:
        return {}

    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return {}

        cur.execute("""
            SELECT DISTINCT ON (ticker) ticker, yes_price
            FROM price_history
            WHERE ticker = ANY(%s)
            ORDER BY ticker, time DESC
        """, (tickers,))

        result = {}
        for row in cur.fetchall():
            if row['yes_price'] is not None:
                result[row['ticker']] = float(row['yes_price'])
        return result


def get_historical_signals(limit: int = 200) -> list:
    """
    Reconstruct historical signals by running strategies against price_history data.
    Returns recent BUY/SELL signals across all tracked markets.

    This is used when the signals table is empty (alerts were sent but not persisted).
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        # Get all tracked markets with enough data points
        cur.execute("""
            SELECT ph.ticker, m.title, m.category, m.expiration_time,
                   COUNT(*) as data_points
            FROM price_history ph
            LEFT JOIN markets m ON ph.ticker = m.ticker
            GROUP BY ph.ticker, m.title, m.category, m.expiration_time
            HAVING COUNT(*) >= 20
            ORDER BY COUNT(*) DESC
            LIMIT 50
        """)

        markets_info = cur.fetchall()
        if not markets_info:
            return []

        all_signals = []

        for market in markets_info:
            ticker = market['ticker']

            # Get OHLCV-like data for this market (use raw prices as close prices)
            cur.execute("""
                SELECT time, yes_price, volume
                FROM price_history
                WHERE ticker = %s
                ORDER BY time ASC
            """, (ticker,))

            rows = cur.fetchall()
            if len(rows) < 20:
                continue

            closes = [float(r['yes_price']) for r in rows if r['yes_price'] is not None]
            times = [r['time'] for r in rows if r['yes_price'] is not None]
            volumes = [int(r['volume'] or 0) for r in rows if r['yes_price'] is not None]

            if len(closes) < 20:
                continue

            # Run simple strategies to find signals
            signals = _detect_signals(closes, times, volumes)

            for sig in signals:
                all_signals.append({
                    'id': None,
                    'time': sig['time'].isoformat() if sig['time'] else None,
                    'ticker': ticker,
                    'strategy_id': sig['strategy_id'],
                    'signal_type': sig['type'],
                    'price': sig['price'],
                    'confidence': sig.get('confidence', 0.75),
                    'reason': sig['reason'],
                    'alert_sent': True,
                    'market_title': market['title'],
                    'category': market['category'],
                    'expiration_time': market['expiration_time'].isoformat() if market.get('expiration_time') else None
                })

        # Sort by time descending, limit
        all_signals.sort(key=lambda x: x['time'] or '', reverse=True)
        return all_signals[:limit]


def _detect_signals(closes, times, volumes):
    """Run key strategies against price data and return detected signals."""
    import numpy as np

    # Run binary-market-specific strategies first
    try:
        from .binary_strategies import run_binary_strategies
        binary_signals = run_binary_strategies(closes, times, volumes)
    except ImportError:
        try:
            from binary_strategies import run_binary_strategies
            binary_signals = run_binary_strategies(closes, times, volumes)
        except ImportError:
            binary_signals = []

    closes_arr = np.array(closes)
    signals = []

    # VWAP Reversion (volume-weighted average price)
    volumes_arr = np.array(volumes, dtype=float)
    # Avoid division by zero if all volumes are 0
    cum_vol = np.cumsum(volumes_arr)
    cum_vol = np.where(cum_vol == 0, 1, cum_vol)
    vwap = np.cumsum(closes_arr * volumes_arr) / cum_vol
    deviation = (closes_arr - vwap) / np.where(vwap != 0, vwap, 1)
    position = None

    for i in range(20, len(closes_arr)):
        if deviation[i] < -0.02 and position != 'long':
            signals.append({
                'time': times[i], 'type': 'BUY', 'price': closes[i],
                'reason': 'Price below VWAP', 'strategy_id': 'vwap-reversion',
                'confidence': min(0.9, 0.7 + abs(deviation[i]) * 5)
            })
            position = 'long'
        elif deviation[i] > 0.02 and position == 'long':
            signals.append({
                'time': times[i], 'type': 'SELL', 'price': closes[i],
                'reason': 'Price above VWAP', 'strategy_id': 'vwap-reversion',
                'confidence': min(0.9, 0.7 + abs(deviation[i]) * 5)
            })
            position = None

    # RSI Divergence
    if len(closes_arr) > 15:
        deltas = np.diff(closes_arr)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        period = 14
        if len(gains) >= period:
            avg_gain = np.convolve(gains, np.ones(period)/period, mode='valid')
            avg_loss = np.convolve(losses, np.ones(period)/period, mode='valid')
            rs = np.divide(avg_gain, avg_loss, where=avg_loss != 0)
            rsi = 100 - (100 / (1 + rs))
            offset = len(closes_arr) - len(rsi)
            position = None

            for i in range(len(rsi)):
                idx = i + offset
                if rsi[i] < 30 and position != 'long':
                    signals.append({
                        'time': times[idx], 'type': 'BUY', 'price': closes[idx],
                        'reason': f'RSI oversold ({rsi[i]:.1f})', 'strategy_id': 'rsi-divergence',
                        'confidence': min(0.9, 0.7 + (30 - rsi[i]) / 100)
                    })
                    position = 'long'
                elif rsi[i] > 70 and position == 'long':
                    signals.append({
                        'time': times[idx], 'type': 'SELL', 'price': closes[idx],
                        'reason': f'RSI overbought ({rsi[i]:.1f})', 'strategy_id': 'rsi-divergence',
                        'confidence': min(0.9, 0.7 + (rsi[i] - 70) / 100)
                    })
                    position = None

    # Momentum Breakout
    lookback = 10
    position = None
    for i in range(lookback, len(closes_arr)):
        high = np.max(closes_arr[i-lookback:i])
        low = np.min(closes_arr[i-lookback:i])

        if closes_arr[i] > high and position != 'long':
            signals.append({
                'time': times[i], 'type': 'BUY', 'price': closes[i],
                'reason': 'Breakout above resistance', 'strategy_id': 'momentum-breakout',
                'confidence': 0.75
            })
            position = 'long'
        elif closes_arr[i] < low and position == 'long':
            signals.append({
                'time': times[i], 'type': 'SELL', 'price': closes[i],
                'reason': 'Breakdown below support', 'strategy_id': 'momentum-breakout',
                'confidence': 0.75
            })
            position = None

    # EMA Crossover (Trend Following)
    def ema(prices, period):
        alpha = 2 / (period + 1)
        result = [prices[0]]
        for price in prices[1:]:
            result.append(alpha * price + (1 - alpha) * result[-1])
        return np.array(result)

    ema12 = ema(closes_arr, 12)
    ema26 = ema(closes_arr, 26)
    position = None

    for i in range(27, len(closes_arr)):
        if ema12[i] > ema26[i] and ema12[i-1] <= ema26[i-1] and position != 'long':
            signals.append({
                'time': times[i], 'type': 'BUY', 'price': closes[i],
                'reason': 'Golden cross (EMA12 > EMA26)', 'strategy_id': 'trend-following-ema',
                'confidence': 0.75
            })
            position = 'long'
        elif ema12[i] < ema26[i] and ema12[i-1] >= ema26[i-1] and position == 'long':
            signals.append({
                'time': times[i], 'type': 'SELL', 'price': closes[i],
                'reason': 'Death cross (EMA12 < EMA26)', 'strategy_id': 'trend-following-ema',
                'confidence': 0.75
            })
            position = None

    # Add binary strategy signals
    signals.extend(binary_signals)

    return signals


def get_strategy_performance() -> list:
    """
    Calculate real strategy performance from signals + price_history.
    Returns a list of strategy performance dicts.
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        # First check if we have signals
        cur.execute("SELECT COUNT(*) as cnt FROM signals")
        signal_count = cur.fetchone()['cnt']

        if signal_count == 0:
            # Reconstruct from price_history
            signals = get_historical_signals(500)
        else:
            signals = get_outcomes_data(500)

        if not signals:
            return []

        # Get latest prices for all tickers
        tickers = list(set(s['ticker'] for s in signals if s.get('ticker')))
        latest_prices = get_latest_prices(tickers) if tickers else {}

        # Group by strategy and calculate P&L
        from collections import defaultdict
        strategy_stats = defaultdict(lambda: {
            'wins': 0, 'losses': 0, 'total_pnl': 0.0,
            'trades': [], 'best_pnl': None, 'worst_pnl': None
        })

        for s in signals:
            sid = s.get('strategy_id', 'unknown')
            entry_price = s.get('price')
            ticker = s.get('ticker')
            signal_type = s.get('signal_type')

            if entry_price is None or ticker is None:
                continue

            settlement = latest_prices.get(ticker)
            if settlement is None:
                continue

            # Calculate P&L for binary market
            if signal_type == 'BUY':
                pnl = round((settlement - entry_price) * 100, 2)
            elif signal_type == 'SELL':
                pnl = round((entry_price - settlement) * 100, 2)
            else:
                continue

            stats = strategy_stats[sid]
            if pnl > 0:
                stats['wins'] += 1
            else:
                stats['losses'] += 1
            stats['total_pnl'] += pnl
            stats['trades'].append({
                'ticker': ticker,
                'signal_type': signal_type,
                'entry_price': entry_price,
                'settlement': settlement,
                'pnl': pnl,
                'time': s.get('time'),
                'market_title': s.get('market_title')
            })

            if stats['best_pnl'] is None or pnl > stats['best_pnl']:
                stats['best_pnl'] = pnl
            if stats['worst_pnl'] is None or pnl < stats['worst_pnl']:
                stats['worst_pnl'] = pnl

        # Strategy metadata
        strategy_names = {
            'vwap-reversion': 'VWAP Reversion',
            'rsi-divergence': 'RSI Divergence',
            'momentum-breakout': 'Momentum Breakout',
            'volume-spike': 'Volume Spike Reversal',
            'mean-reversion-bands': 'Bollinger Band Mean Reversion',
            'scalping-spread': 'Scalping Spread',
            'breakout-consolidation': 'Breakout Consolidation',
            'pairs-arbitrage': 'Pairs Arbitrage',
            'trend-following-ema': 'Trend Following EMA',
            'news-momentum': 'News Momentum',
            # Binary market strategies
            'probability-mispricing': 'Probability Mispricing',
            'time-decay': 'Time Decay Convergence',
            'overreaction-reversion': 'Overreaction Reversion',
            'spread-liquidity': 'Spread/Liquidity',
        }

        strategy_types = {
            'vwap-reversion': 'mean-reversion',
            'rsi-divergence': 'mean-reversion',
            'momentum-breakout': 'momentum',
            'volume-spike': 'volume',
            'mean-reversion-bands': 'mean-reversion',
            'scalping-spread': 'scalping',
            'breakout-consolidation': 'breakout',
            'pairs-arbitrage': 'arbitrage',
            'trend-following-ema': 'trend',
            'news-momentum': 'momentum',
            # Binary market strategies
            'probability-mispricing': 'probability',
            'time-decay': 'convergence',
            'overreaction-reversion': 'mean-reversion',
            'spread-liquidity': 'volume',
        }

        results = []
        for sid, stats in strategy_stats.items():
            total = stats['wins'] + stats['losses']
            win_rate = (stats['wins'] / total * 100) if total > 0 else 0

            results.append({
                'id': sid,
                'name': strategy_names.get(sid, sid.replace('-', ' ').title()),
                'type': strategy_types.get(sid, 'other'),
                'totalTrades': total,
                'wins': stats['wins'],
                'losses': stats['losses'],
                'winRate': round(win_rate, 1),
                'totalPnL': round(stats['total_pnl'], 2),
                'bestTrade': stats['best_pnl'],
                'worstTrade': stats['worst_pnl'],
                'avgPnL': round(stats['total_pnl'] / total, 2) if total > 0 else 0
            })

        # Sort by total P&L descending
        results.sort(key=lambda x: x['totalPnL'], reverse=True)
        return results


def get_dashboard_summary() -> dict:
    """
    Get real aggregate dashboard metrics from DB data.
    """
    perf = get_strategy_performance()

    if not perf:
        return {
            'totalPnL': 0,
            'winRate': 0,
            'totalTrades': 0,
            'bestStrategy': '-',
            'activeStrategies': 0,
            'lastUpdated': datetime.utcnow().isoformat()
        }

    top3 = perf[:3]  # Already sorted by P&L desc
    total_pnl = sum(s['totalPnL'] for s in top3)
    total_trades = sum(s['totalTrades'] for s in top3)
    total_wins = sum(s['wins'] for s in top3)
    win_rate = (total_wins / total_trades * 100) if total_trades > 0 else 0

    best = perf[0] if perf else None

    return {
        'totalPnL': round(total_pnl, 2),
        'winRate': round(win_rate, 1),
        'totalTrades': total_trades,
        'bestStrategy': best['name'] if best else '-',
        'activeStrategies': len(perf),
        'lastUpdated': datetime.utcnow().isoformat()
    }


def get_recent_trades(limit: int = 20) -> list:
    """
    Get recent signals with P&L from real data.
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        # Check signals table first
        cur.execute("SELECT COUNT(*) as cnt FROM signals")
        signal_count = cur.fetchone()['cnt']

        if signal_count > 0:
            signals = get_outcomes_data(limit)
        else:
            signals = get_historical_signals(limit)

        if not signals:
            return []

        # Get latest prices
        tickers = list(set(s['ticker'] for s in signals if s.get('ticker')))
        latest_prices = get_latest_prices(tickers) if tickers else {}

        trades = []
        for s in signals[:limit]:
            entry_price = s.get('price')
            ticker = s.get('ticker')
            signal_type = s.get('signal_type')
            settlement = latest_prices.get(ticker)

            pnl = None
            if entry_price is not None and settlement is not None:
                if signal_type == 'BUY':
                    pnl = round((settlement - entry_price) * 100, 2)
                elif signal_type == 'SELL':
                    pnl = round((entry_price - settlement) * 100, 2)

            trades.append({
                'time': s.get('time'),
                'ticker': ticker,
                'market_title': s.get('market_title'),
                'strategy_id': s.get('strategy_id'),
                'signal_type': signal_type,
                'entry_price': entry_price,
                'current_price': settlement,
                'pnl': pnl,
                'confidence': s.get('confidence')
            })

        return trades


def get_cached_settlements() -> dict:
    """
    Get cached settlement results from the markets table.
    Returns {ticker: {'result': 'yes'/'no', 'settled_at': datetime}} for settled markets.
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return {}

        cur.execute("""
            SELECT ticker, settlement_result, settled_at
            FROM markets
            WHERE settlement_result IS NOT NULL
        """)

        result = {}
        for row in cur.fetchall():
            result[row['ticker']] = {
                'result': row['settlement_result'],
                'settled_at': row['settled_at']
            }
        return result


def cache_settlement(ticker: str, result: str):
    """
    Cache a market settlement result.
    Args:
        ticker: Market ticker
        result: 'yes' or 'no'
    """
    with get_cursor() as cur:
        if cur is None:
            return

        cur.execute("""
            UPDATE markets
            SET settlement_result = %s,
                settled_at = NOW(),
                market_status = 'settled'
            WHERE ticker = %s
        """, (result, ticker))


def get_unsettled_tickers() -> list:
    """Get tickers that have signals but no cached settlement result."""
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return []

        cur.execute("""
            SELECT DISTINCT m.ticker
            FROM markets m
            WHERE m.settlement_result IS NULL
              AND m.ticker IN (
                  SELECT DISTINCT ticker FROM signals WHERE ticker IS NOT NULL
                  UNION
                  SELECT DISTINCT ticker FROM price_history
              )
            LIMIT 50
        """)

        return [row['ticker'] for row in cur.fetchall()]


def get_latest_price(ticker: str) -> float:
    """
    Get the most recent yes_price from price_history for a ticker.

    Args:
        ticker: Market ticker

    Returns:
        Latest yes_price as float, or None if not found
    """
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return None

        cur.execute("""
            SELECT yes_price
            FROM price_history
            WHERE ticker = %s
            ORDER BY time DESC
            LIMIT 1
        """, (ticker,))

        row = cur.fetchone()
        if row and row['yes_price'] is not None:
            return float(row['yes_price'])
        return None
