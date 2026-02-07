"""
Correlation Analyzer - Pairwise correlation matrix from price_history.
Cluster detection and divergence opportunity surfacing.
"""
import logging
import numpy as np
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

from .database import get_cursor, is_configured

logger = logging.getLogger(__name__)


class CorrelationAnalyzer:
    """Computes pairwise market correlations and identifies divergence opportunities."""

    def compute_correlations(self, hours: int = 168) -> dict:
        """
        Compute pairwise Pearson correlation matrix for all tickers with sufficient data.

        Args:
            hours: Hours of historical data to use (default 7 days)

        Returns:
            {tickers, matrix, pairs}
        """
        if not is_configured():
            return {'tickers': [], 'matrix': [], 'pairs': []}

        with get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return {'tickers': [], 'matrix': [], 'pairs': []}

            # Get tickers with sufficient data points
            cur.execute("""
                SELECT ticker, COUNT(*) as cnt
                FROM price_history
                WHERE time > NOW() - INTERVAL '%s hours'
                  AND yes_price IS NOT NULL
                GROUP BY ticker
                HAVING COUNT(*) >= 50
                ORDER BY COUNT(*) DESC
                LIMIT 50
            """, (hours,))
            ticker_rows = cur.fetchall()

            if len(ticker_rows) < 2:
                return {'tickers': [], 'matrix': [], 'pairs': []}

            tickers = [r['ticker'] for r in ticker_rows]

            # Get price series for each ticker
            price_series = {}
            for ticker in tickers:
                cur.execute("""
                    SELECT time, yes_price FROM price_history
                    WHERE ticker = %s AND time > NOW() - INTERVAL '%s hours'
                      AND yes_price IS NOT NULL
                    ORDER BY time ASC
                """, (ticker, hours))
                rows = cur.fetchall()
                if rows:
                    price_series[ticker] = [float(r['yes_price']) for r in rows]

        # Filter to tickers that have data
        tickers = [t for t in tickers if t in price_series and len(price_series[t]) >= 50]
        if len(tickers) < 2:
            return {'tickers': [], 'matrix': [], 'pairs': []}

        # Normalize series to same length (use min length)
        min_len = min(len(price_series[t]) for t in tickers)
        aligned = {t: price_series[t][-min_len:] for t in tickers}

        # Look up market titles for all tickers
        ticker_titles = {}
        ticker_categories = {}
        with get_cursor(dict_cursor=True) as cur2:
            if cur2 is not None:
                cur2.execute("""
                    SELECT ticker, title, category FROM markets
                    WHERE ticker = ANY(%s)
                """, (tickers,))
                for row in cur2.fetchall():
                    ticker_titles[row['ticker']] = row['title'] or row['ticker']
                    ticker_categories[row['ticker']] = row['category'] or 'Other'

        # Compute correlation matrix
        n = len(tickers)
        matrix = [[0.0] * n for _ in range(n)]
        pairs = []

        for i in range(n):
            for j in range(n):
                if i == j:
                    matrix[i][j] = 1.0
                elif j > i:
                    corr = float(np.corrcoef(aligned[tickers[i]], aligned[tickers[j]])[0, 1])
                    if np.isnan(corr):
                        corr = 0.0
                    matrix[i][j] = round(corr, 4)
                    matrix[j][i] = round(corr, 4)
                    pairs.append({
                        'ticker_a': tickers[i],
                        'ticker_b': tickers[j],
                        'title_a': ticker_titles.get(tickers[i], tickers[i]),
                        'title_b': ticker_titles.get(tickers[j], tickers[j]),
                        'category_a': ticker_categories.get(tickers[i], 'Other'),
                        'category_b': ticker_categories.get(tickers[j], 'Other'),
                        'correlation': round(corr, 4)
                    })

        # Sort pairs by absolute correlation (strongest first)
        pairs.sort(key=lambda p: abs(p['correlation']), reverse=True)

        # Build ticker→title map for frontend labels
        ticker_labels = {t: ticker_titles.get(t, t) for t in tickers}

        return {
            'tickers': tickers,
            'ticker_labels': ticker_labels,
            'matrix': matrix,
            'pairs': pairs[:100]
        }

    def find_divergences(self, threshold: float = 0.7) -> List[dict]:
        """
        Identify pairs with high historical correlation where recent prices diverge.

        Args:
            threshold: Minimum historical correlation to consider

        Returns:
            List of divergence opportunities
        """
        # Compute long-term correlations
        long_term = self.compute_correlations(hours=168)  # 7 days
        short_term = self.compute_correlations(hours=24)  # 1 day

        if not long_term['pairs'] or not short_term['pairs']:
            return []

        # Build lookup for short-term correlations
        short_lookup = {}
        for p in short_term['pairs']:
            key = tuple(sorted([p['ticker_a'], p['ticker_b']]))
            short_lookup[key] = p['correlation']

        divergences = []
        for pair in long_term['pairs']:
            if abs(pair['correlation']) < threshold:
                continue

            key = tuple(sorted([pair['ticker_a'], pair['ticker_b']]))
            recent_corr = short_lookup.get(key)
            if recent_corr is None:
                continue

            # Divergence = significant drop in correlation
            corr_change = abs(pair['correlation']) - abs(recent_corr)
            if corr_change > 0.2:
                divergences.append({
                    'ticker_a': pair['ticker_a'],
                    'ticker_b': pair['ticker_b'],
                    'historical_correlation': pair['correlation'],
                    'recent_correlation': recent_corr,
                    'divergence_score': round(corr_change, 4)
                })

        divergences.sort(key=lambda d: d['divergence_score'], reverse=True)
        return divergences[:20]

    def get_clusters(self, threshold: float = 0.6) -> List[List[str]]:
        """
        Group correlated markets using simple threshold-based clustering.

        Args:
            threshold: Minimum correlation to be in same cluster

        Returns:
            List of ticker groups
        """
        data = self.compute_correlations(hours=168)
        if not data['tickers']:
            return []

        tickers = data['tickers']
        matrix = data['matrix']
        n = len(tickers)

        # Union-Find for clustering
        parent = list(range(n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(x, y):
            px, py = find(x), find(y)
            if px != py:
                parent[px] = py

        for i in range(n):
            for j in range(i + 1, n):
                if abs(matrix[i][j]) >= threshold:
                    union(i, j)

        raw_clusters = defaultdict(list)
        for i in range(n):
            raw_clusters[find(i)].append(i)

        # Only return clusters with 2+ members, enriched with metadata
        # Look up titles/categories
        ticker_titles = {}
        ticker_categories = {}
        with get_cursor(dict_cursor=True) as cur:
            if cur is not None:
                cur.execute("""
                    SELECT ticker, title, category FROM markets
                    WHERE ticker = ANY(%s)
                """, (tickers,))
                for row in cur.fetchall():
                    ticker_titles[row['ticker']] = row['title'] or row['ticker']
                    ticker_categories[row['ticker']] = row['category'] or 'Other'

        enriched = []
        for indices in raw_clusters.values():
            if len(indices) < 2:
                continue
            group_tickers = [tickers[i] for i in indices]
            # Compute average internal correlation
            corr_sum, corr_count = 0.0, 0
            for a in indices:
                for b in indices:
                    if a < b:
                        corr_sum += abs(matrix[a][b])
                        corr_count += 1
            avg_corr = round(corr_sum / corr_count, 3) if corr_count > 0 else 0.0
            # Dominant category
            cats = [ticker_categories.get(t, 'Other') for t in group_tickers]
            dominant_cat = max(set(cats), key=cats.count) if cats else 'Other'
            enriched.append({
                'tickers': group_tickers,
                'titles': [ticker_titles.get(t, t) for t in group_tickers],
                'avg_correlation': avg_corr,
                'dominant_category': dominant_cat,
                'count': len(group_tickers)
            })
        enriched.sort(key=lambda c: c['count'], reverse=True)
        return enriched
