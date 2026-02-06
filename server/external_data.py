"""
External Data - RSS feed polling and keyword-based sentiment scoring.
Enriches signal confidence with news context.
"""
import logging
import threading
import time
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from collections import defaultdict

logger = logging.getLogger(__name__)

# RSS feed URLs for financial/political news
RSS_FEEDS = {
    'Economics': [
        'https://feeds.reuters.com/reuters/businessNews',
        'https://feeds.reuters.com/reuters/economicsNews',
    ],
    'Politics': [
        'https://feeds.reuters.com/reuters/politicsNews',
    ],
    'Crypto': [
        'https://cointelegraph.com/rss',
    ],
    'Markets': [
        'https://feeds.reuters.com/reuters/marketsNews',
    ],
}

# Sentiment keywords (positive/negative)
POSITIVE_KEYWORDS = [
    'surge', 'rally', 'gain', 'rise', 'bullish', 'growth', 'record high',
    'optimism', 'beat expectations', 'upgrade', 'strong', 'expand', 'boost',
    'approval', 'pass', 'win', 'victory', 'increase', 'profit', 'recovery'
]
NEGATIVE_KEYWORDS = [
    'crash', 'plunge', 'drop', 'fall', 'bearish', 'recession', 'record low',
    'pessimism', 'miss expectations', 'downgrade', 'weak', 'contract', 'cut',
    'reject', 'fail', 'defeat', 'loss', 'decrease', 'deficit', 'crisis',
    'default', 'shutdown', 'collapse'
]


class NewsFeed:
    """Polls RSS feeds and stores headlines with timestamps."""

    def __init__(self, poll_interval: int = 600):
        self.poll_interval = poll_interval
        self.headlines: List[dict] = []
        self.lock = threading.Lock()
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.last_poll: Optional[datetime] = None

    def start(self):
        """Start background polling."""
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._poll_loop, daemon=True)
        self.thread.start()
        logger.info(f"[NewsFeed] Started polling every {self.poll_interval}s")

    def stop(self):
        """Stop background polling."""
        self.running = False

    def _poll_loop(self):
        """Background polling loop."""
        time.sleep(20)  # Initial delay
        while self.running:
            self._fetch_all_feeds()
            time.sleep(self.poll_interval)

    def _fetch_all_feeds(self):
        """Fetch headlines from all configured RSS feeds."""
        import xml.etree.ElementTree as ET
        try:
            import requests
        except ImportError:
            return

        new_headlines = []
        for category, urls in RSS_FEEDS.items():
            for url in urls:
                try:
                    resp = requests.get(url, timeout=10, headers={
                        'User-Agent': 'PolymarketAssistant/1.0'
                    })
                    if resp.status_code != 200:
                        continue

                    root = ET.fromstring(resp.content)
                    # Handle both RSS and Atom formats
                    items = root.findall('.//item') or root.findall('.//{http://www.w3.org/2005/Atom}entry')

                    for item in items[:10]:  # Limit per feed
                        title = item.findtext('title') or item.findtext('{http://www.w3.org/2005/Atom}title') or ''
                        pub_date = item.findtext('pubDate') or item.findtext('{http://www.w3.org/2005/Atom}published') or ''
                        link = item.findtext('link') or ''
                        if not link:
                            link_elem = item.find('{http://www.w3.org/2005/Atom}link')
                            if link_elem is not None:
                                link = link_elem.get('href', '')

                        if title:
                            new_headlines.append({
                                'title': title.strip(),
                                'category': category,
                                'pub_date': pub_date,
                                'link': link,
                                'fetched_at': datetime.utcnow().isoformat()
                            })
                except Exception as e:
                    logger.debug(f"[NewsFeed] Error fetching {url}: {e}")

        with self.lock:
            self.headlines = new_headlines + self.headlines
            # Keep only last 200 headlines
            self.headlines = self.headlines[:200]
            self.last_poll = datetime.utcnow()

        if new_headlines:
            logger.info(f"[NewsFeed] Fetched {len(new_headlines)} headlines")

    def get_recent_news(self, category: Optional[str] = None, hours: int = 24, limit: int = 20) -> List[dict]:
        """Get recent headlines, optionally filtered by category."""
        with self.lock:
            results = self.headlines[:]

        if category and category != 'all':
            results = [h for h in results if h['category'].lower() == category.lower()]

        return results[:limit]

    def get_status(self) -> dict:
        """Get feed status."""
        with self.lock:
            return {
                'running': self.running,
                'headlines_cached': len(self.headlines),
                'last_poll': self.last_poll.isoformat() if self.last_poll else None
            }


# Global instance (set when initialized in app.py)
_sentiment_scorer_instance = None


class SentimentScorer:
    """Keyword-based sentiment scoring for market-headline relevance."""

    def __init__(self, news_feed: NewsFeed):
        self.news_feed = news_feed

    def get_sentiment_score(self, ticker: str, category: Optional[str] = None,
                            market_title: str = '') -> float:
        """
        Score sentiment for a market based on recent headlines.

        Returns:
            Score between -1.0 (very negative) and 1.0 (very positive), 0.0 = neutral
        """
        headlines = self.news_feed.get_recent_news(category=category, hours=24, limit=50)
        if not headlines:
            return 0.0

        # Build keywords from market title
        title_words = set(re.findall(r'\w+', (market_title or ticker).lower()))
        # Remove common words
        stop_words = {'the', 'a', 'an', 'in', 'on', 'at', 'to', 'for', 'of', 'by', 'is', 'will', 'above', 'below'}
        title_words -= stop_words

        total_score = 0.0
        relevant_count = 0

        for headline in headlines:
            h_lower = headline['title'].lower()
            h_words = set(re.findall(r'\w+', h_lower))

            # Check keyword overlap with market title
            overlap = title_words & h_words
            if not overlap and len(title_words) > 0:
                continue

            relevant_count += 1

            # Score based on sentiment keywords
            pos_count = sum(1 for kw in POSITIVE_KEYWORDS if kw in h_lower)
            neg_count = sum(1 for kw in NEGATIVE_KEYWORDS if kw in h_lower)

            if pos_count + neg_count > 0:
                headline_score = (pos_count - neg_count) / (pos_count + neg_count)
                total_score += headline_score

        if relevant_count == 0:
            return 0.0

        # Normalize to [-1, 1] range
        avg_score = total_score / relevant_count
        return max(-1.0, min(1.0, avg_score))

    def get_sentiment_adjustment(self, ticker: str, category: Optional[str] = None,
                                  market_title: str = '') -> float:
        """
        Get confidence adjustment based on sentiment.

        Returns:
            Adjustment value between -0.04 and +0.04
        """
        score = self.get_sentiment_score(ticker, category, market_title)
        return round(score * 0.04, 4)
