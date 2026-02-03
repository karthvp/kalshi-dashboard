"""
Kalshi API Client for fetching market data
"""
import requests
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import sys
import os

# Add parent directory to path for config import
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from config import KALSHI_API_KEY, KALSHI_API_BASE_URL
except ImportError:
    KALSHI_API_KEY = os.environ.get('KALSHI_API_KEY', '')
    KALSHI_API_BASE_URL = "https://trading-api.kalshi.com/trade-api/v2"


class KalshiClient:
    """Client for interacting with the Kalshi API."""

    def __init__(self, api_key: str = None):
        self.api_key = api_key or KALSHI_API_KEY
        self.base_url = KALSHI_API_BASE_URL
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        })
        self._rate_limit_remaining = 100
        self._rate_limit_reset = 0

    def _request(self, method: str, endpoint: str, params: Dict = None, data: Dict = None) -> Dict:
        """Make a rate-limited request to the API."""
        # Simple rate limiting
        if self._rate_limit_remaining < 5:
            sleep_time = max(0, self._rate_limit_reset - time.time())
            if sleep_time > 0:
                time.sleep(sleep_time)

        url = f"{self.base_url}{endpoint}"

        try:
            response = self.session.request(method, url, params=params, json=data, timeout=30)

            # Update rate limit info from headers
            self._rate_limit_remaining = int(response.headers.get('X-RateLimit-Remaining', 100))
            self._rate_limit_reset = int(response.headers.get('X-RateLimit-Reset', 0))

            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"API request failed: {e}")
            return {}

    def get_events(self, status: str = None, series_ticker: str = None, limit: int = 100) -> List[Dict]:
        """Get list of events (market categories)."""
        params = {'limit': limit}
        if status:
            params['status'] = status
        if series_ticker:
            params['series_ticker'] = series_ticker

        result = self._request('GET', '/events', params=params)
        return result.get('events', [])

    def get_markets(self, event_ticker: str = None, status: str = None,
                    series_ticker: str = None, limit: int = 100, cursor: str = None) -> Dict:
        """Get list of markets."""
        params = {'limit': limit}
        if event_ticker:
            params['event_ticker'] = event_ticker
        if status:
            params['status'] = status
        if series_ticker:
            params['series_ticker'] = series_ticker
        if cursor:
            params['cursor'] = cursor

        return self._request('GET', '/markets', params=params)

    def get_market(self, ticker: str) -> Dict:
        """Get details for a specific market."""
        return self._request('GET', f'/markets/{ticker}')

    def get_market_history(self, ticker: str, min_ts: int = None, max_ts: int = None,
                          limit: int = 1000) -> List[Dict]:
        """Get historical candlestick data for a market."""
        params = {'limit': limit}
        if min_ts:
            params['min_ts'] = min_ts
        if max_ts:
            params['max_ts'] = max_ts

        result = self._request('GET', f'/markets/{ticker}/history', params=params)
        return result.get('history', [])

    def get_trades(self, ticker: str = None, limit: int = 100, cursor: str = None) -> Dict:
        """Get recent trades for a market or all markets."""
        params = {'limit': limit}
        if ticker:
            params['ticker'] = ticker
        if cursor:
            params['cursor'] = cursor

        return self._request('GET', '/markets/trades', params=params)

    def get_orderbook(self, ticker: str, depth: int = 10) -> Dict:
        """Get orderbook for a market."""
        params = {'depth': depth}
        return self._request('GET', f'/markets/{ticker}/orderbook', params=params)

    def get_series(self, limit: int = 100) -> List[Dict]:
        """Get list of series (market categories)."""
        params = {'limit': limit}
        result = self._request('GET', '/series', params=params)
        return result.get('series', [])

    # Convenience methods for backtesting

    def fetch_historical_data(self, ticker: str, days_back: int = 30) -> List[Dict]:
        """Fetch historical price data for backtesting."""
        end_ts = int(datetime.now().timestamp())
        start_ts = int((datetime.now() - timedelta(days=days_back)).timestamp())

        all_history = []
        history = self.get_market_history(ticker, min_ts=start_ts, max_ts=end_ts)
        all_history.extend(history)

        return sorted(all_history, key=lambda x: x.get('ts', 0))

    def get_active_markets_by_category(self, category: str = None) -> List[Dict]:
        """Get active markets, optionally filtered by category."""
        markets_data = self.get_markets(status='open', limit=200)
        markets = markets_data.get('markets', [])

        if category:
            # Filter by category/series if specified
            markets = [m for m in markets if category.lower() in m.get('series_ticker', '').lower()]

        return markets

    def get_market_categories(self) -> List[str]:
        """Get unique market categories."""
        series = self.get_series()
        return [s.get('ticker', '') for s in series]


# Helper functions for data transformation

def transform_to_ohlcv(history: List[Dict]) -> List[Dict]:
    """Transform Kalshi history data to OHLCV format."""
    ohlcv = []
    for candle in history:
        ohlcv.append({
            'date': datetime.fromtimestamp(candle.get('ts', 0)).isoformat(),
            'timestamp': candle.get('ts', 0),
            'open': candle.get('open_price', 0) / 100,  # Convert cents to dollars
            'high': candle.get('high_price', 0) / 100,
            'low': candle.get('low_price', 0) / 100,
            'close': candle.get('close_price', candle.get('yes_price', 0)) / 100,
            'volume': candle.get('volume', 0)
        })
    return ohlcv


def transform_market_data(market: Dict) -> Dict:
    """Transform Kalshi market data to dashboard format."""
    return {
        'id': market.get('ticker', ''),
        'title': market.get('title', ''),
        'subtitle': market.get('subtitle', ''),
        'category': market.get('category', market.get('series_ticker', '')),
        'yesPrice': market.get('yes_bid', 0) / 100,
        'noPrice': market.get('no_bid', 0) / 100,
        'volume': market.get('volume', 0),
        'openInterest': market.get('open_interest', 0),
        'expiresAt': market.get('expiration_time', ''),
        'status': market.get('status', ''),
        'result': market.get('result', '')
    }
