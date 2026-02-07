"""
Kalshi API Client for fetching market data
Uses RSA-PSS signature authentication (API v2)
"""
import re
import requests
import time
import base64
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import sys
import os

# Cryptography imports for RSA-PSS signing
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.backends import default_backend

# Add parent directory to path for config import
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from config import KALSHI_API_KEY, KALSHI_API_BASE_URL, KALSHI_PRIVATE_KEY_PATH
except ImportError:
    KALSHI_API_KEY = os.environ.get('KALSHI_API_KEY', '')
    KALSHI_API_BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"
    KALSHI_PRIVATE_KEY_PATH = os.path.expanduser("~/.kalshi-private.key")

# Check for private key directly in environment variable (for Replit/cloud deployment)
KALSHI_PRIVATE_KEY_ENV = os.environ.get('KALSHI_PRIVATE_KEY', '')


def load_private_key_from_string(key_string: str):
    """Load RSA private key from PEM string."""
    # Handle escaped newlines from environment variables
    key_string = key_string.replace('\\n', '\n')

    # Handle space-separated format (common in environment variables)
    # Convert: "-----BEGIN RSA PRIVATE KEY----- MIIE... -----END RSA PRIVATE KEY-----"
    # To proper PEM format with newlines
    if '-----BEGIN' in key_string and '\n' not in key_string:
        # Extract header and footer
        import re
        match = re.match(r'(-----BEGIN [^-]+-----)(.+)(-----END [^-]+-----)', key_string)
        if match:
            header, body, footer = match.groups()
            # Clean up body - remove spaces and wrap at 64 chars
            body = body.strip().replace(' ', '')
            wrapped_body = '\n'.join(body[i:i+64] for i in range(0, len(body), 64))
            key_string = f"{header}\n{wrapped_body}\n{footer}"

    private_key = serialization.load_pem_private_key(
        key_string.encode('utf-8'),
        password=None,
        backend=default_backend()
    )
    return private_key


def load_private_key(key_path: str):
    """Load RSA private key from PEM file."""
    with open(key_path, 'rb') as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=None,
            backend=default_backend()
        )
    return private_key


def sign_request(private_key, timestamp: str, method: str, path: str) -> str:
    """
    Sign request using RSA-PSS with SHA-256.

    Args:
        private_key: RSA private key object
        timestamp: Unix timestamp in milliseconds as string
        method: HTTP method (GET, POST, etc.)
        path: API path without query string (e.g., /trade-api/v2/markets)

    Returns:
        Base64-encoded signature
    """
    # Remove query string from path for signing
    path_without_query = path.split('?')[0]

    # Message format: timestamp + method + path
    message = f"{timestamp}{method}{path_without_query}".encode('utf-8')

    # Sign with RSA-PSS
    signature = private_key.sign(
        message,
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.DIGEST_LENGTH
        ),
        hashes.SHA256()
    )

    return base64.b64encode(signature).decode('utf-8')


class KalshiClient:
    """Client for interacting with the Kalshi API using RSA-PSS authentication."""

    def __init__(self, api_key: str = None, private_key_path: str = None):
        self.api_key = api_key or KALSHI_API_KEY
        self.private_key_path = private_key_path or KALSHI_PRIVATE_KEY_PATH
        self.base_url = KALSHI_API_BASE_URL
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        })
        self._rate_limit_remaining = 100
        self._rate_limit_reset = 0

        # Load private key - try environment variable first (for Replit/cloud), then file
        self.private_key = None

        if KALSHI_PRIVATE_KEY_ENV:
            # Load from environment variable (Replit Secrets / cloud deployment)
            try:
                self.private_key = load_private_key_from_string(KALSHI_PRIVATE_KEY_ENV)
                print("[KalshiAPI] Private key loaded from environment variable")
            except Exception as e:
                print(f"[KalshiAPI] Warning: Could not load private key from env: {e}")

        if not self.private_key:
            # Fall back to file (local development)
            try:
                self.private_key = load_private_key(self.private_key_path)
                print(f"[KalshiAPI] Private key loaded from {self.private_key_path}")
            except Exception as e:
                print(f"[KalshiAPI] Warning: Could not load private key from file: {e}")

    def _get_auth_headers(self, method: str, path: str) -> Dict[str, str]:
        """Generate authentication headers for a request."""
        if not self.private_key:
            raise ValueError("Private key not loaded - cannot authenticate")

        # Timestamp in milliseconds
        timestamp = str(int(time.time() * 1000))

        # Sign the request
        signature = sign_request(self.private_key, timestamp, method, path)

        return {
            'KALSHI-ACCESS-KEY': self.api_key,
            'KALSHI-ACCESS-SIGNATURE': signature,
            'KALSHI-ACCESS-TIMESTAMP': timestamp
        }

    def _request(self, method: str, endpoint: str, params: Dict = None, data: Dict = None) -> Dict:
        """Make an authenticated request to the API."""
        # Simple rate limiting
        if self._rate_limit_remaining < 5:
            sleep_time = max(0, self._rate_limit_reset - time.time())
            if sleep_time > 0:
                time.sleep(sleep_time)

        url = f"{self.base_url}{endpoint}"

        # Build full path for signing (includes /trade-api/v2 prefix)
        full_path = f"/trade-api/v2{endpoint}"
        if params:
            query_string = '&'.join(f"{k}={v}" for k, v in params.items() if v is not None)
            if query_string:
                full_path = f"{full_path}?{query_string}"

        try:
            # Get authentication headers
            auth_headers = self._get_auth_headers(method, full_path)

            response = self.session.request(
                method,
                url,
                params=params,
                json=data,
                headers=auth_headers,
                timeout=30
            )

            # Update rate limit info from headers
            self._rate_limit_remaining = int(response.headers.get('X-RateLimit-Remaining', 100))
            self._rate_limit_reset = int(response.headers.get('X-RateLimit-Reset', 0))

            if response.status_code == 401:
                print(f"[KalshiAPI] Authentication failed (401). Check API key and private key.")
                print(f"[KalshiAPI] Response: {response.text[:500]}")
                return {}

            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"[KalshiAPI] Request failed: {e}")
            if hasattr(e, 'response') and e.response is not None:
                print(f"[KalshiAPI] Response status: {e.response.status_code}")
                print(f"[KalshiAPI] Response body: {e.response.text[:500]}")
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

    def get_all_markets(self, status: str = 'open', max_pages: int = 10) -> List[Dict]:
        """Fetch all markets using cursor-based pagination."""
        all_markets = []
        cursor = None
        for _ in range(max_pages):
            result = self.get_markets(status=status, limit=200, cursor=cursor)
            markets = result.get('markets', [])
            if not markets:
                break
            all_markets.extend(markets)
            cursor = result.get('cursor')
            if not cursor:
                break
        return all_markets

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


def get_kalshi_url(ticker: str, title: str, series_ticker: str = '') -> Optional[str]:
    """Construct Kalshi market web URL from ticker and title."""
    if not ticker:
        return None
    series = (series_ticker or ticker.split('-')[0]).lower()
    slug = re.sub(r'[^\w\s-]', '', title.lower())
    slug = re.sub(r'[\s_]+', '-', slug).strip('-')
    return f"https://kalshi.com/markets/{series}/{slug}/{ticker.lower()}"


def transform_market_data(market: Dict) -> Dict:
    """Transform Kalshi market data to dashboard format."""
    ticker = market.get('ticker', '')

    # Infer category from ticker prefix since API doesn't always include it
    category = market.get('category', market.get('series_ticker', ''))
    if not category:
        ticker_prefix = ticker.split('-')[0] if '-' in ticker else ticker
        category_map = {
            'KXFED': 'Economics',
            'KXGDP': 'Economics',
            'KXCPI': 'Economics',
            'KXJOBS': 'Economics',
            'KXINX': 'Indices',
            'KXBTC': 'Crypto',
            'KXETH': 'Crypto',
            'KXPRES': 'Politics',
            'KXSENATE': 'Politics',
            'KXHOUSE': 'Politics',
        }
        category = category_map.get(ticker_prefix, 'Other')

    yes_bid = market.get('yes_bid', 0)
    yes_ask = market.get('yes_ask', 0)
    no_bid = market.get('no_bid', 0)
    no_ask = market.get('no_ask', 0)
    last_price = market.get('last_price', 0)

    return {
        'id': ticker,
        'ticker': ticker,  # Include both for frontend compatibility
        'title': market.get('title', ''),
        'subtitle': market.get('subtitle', ''),
        'category': category,
        'eventTicker': market.get('event_ticker', ''),  # For binary vs multi-outcome detection
        'yesPrice': yes_bid / 100,
        'noPrice': no_bid / 100,
        'yesAsk': yes_ask / 100 if yes_ask else None,
        'noAsk': no_ask / 100 if no_ask else None,
        'lastPrice': last_price / 100 if last_price else None,
        'spread': yes_ask - yes_bid if (yes_ask and yes_bid) else None,
        'volume': market.get('volume', 0),
        'openInterest': market.get('open_interest', 0),
        'expiresAt': market.get('expiration_time', ''),
        'status': market.get('status', ''),
        'result': market.get('result', ''),
        'webUrl': get_kalshi_url(ticker, market.get('title', ''), market.get('series_ticker', ''))
    }
