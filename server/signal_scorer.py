"""
Signal Strength Calculator - Calibrated confidence from historical performance.
Uses real win rates from the database as base confidence, adjusted by technical indicators.
"""
import time
import numpy as np
from typing import List, Dict, Optional


# Cached strategy win rates (refreshed every 10 minutes)
_win_rate_cache: Dict[str, float] = {}
_cache_timestamp: float = 0
_CACHE_TTL = 600  # 10 minutes


def _get_strategy_win_rates() -> Dict[str, float]:
    """Get cached strategy win rates from database."""
    global _win_rate_cache, _cache_timestamp

    now = time.time()
    if _win_rate_cache and (now - _cache_timestamp) < _CACHE_TTL:
        return _win_rate_cache

    try:
        from .database import get_cursor, is_configured
        if not is_configured():
            return _win_rate_cache

        with get_cursor() as cur:
            if cur is None:
                return _win_rate_cache

            # Get win rate per strategy from settled signals
            cur.execute("""
                SELECT
                    s.strategy_id,
                    COUNT(*) as total,
                    COUNT(*) FILTER (
                        WHERE (s.signal_type = 'BUY' AND ph.yes_price > s.price)
                           OR (s.signal_type = 'SELL' AND ph.yes_price < s.price)
                    ) as wins
                FROM signals s
                LEFT JOIN LATERAL (
                    SELECT yes_price FROM price_history ph
                    WHERE ph.ticker = s.ticker
                    ORDER BY ph.recorded_at DESC
                    LIMIT 1
                ) ph ON true
                WHERE s.strategy_id IS NOT NULL
                  AND ph.yes_price IS NOT NULL
                GROUP BY s.strategy_id
                HAVING COUNT(*) >= 3
            """)

            rows = cur.fetchall()
            win_rates = {}
            for row in rows:
                strategy_id = row[0]
                total = row[1]
                wins = row[2]
                win_rates[strategy_id] = wins / total if total > 0 else 0.5

            _win_rate_cache = win_rates
            _cache_timestamp = now

    except Exception:
        pass

    return _win_rate_cache


def calculate_rsi(prices: List[float], period: int = 14) -> List[float]:
    """Calculate RSI indicator."""
    if len(prices) < period + 1:
        return [50.0] * len(prices)

    deltas = np.diff(prices)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)

    avg_gain = np.convolve(gains, np.ones(period)/period, mode='valid')
    avg_loss = np.convolve(losses, np.ones(period)/period, mode='valid')

    rs = np.divide(avg_gain, avg_loss, where=avg_loss != 0, out=np.ones_like(avg_gain))
    rsi = 100 - (100 / (1 + rs))

    padding = [50.0] * (len(prices) - len(rsi))
    return padding + list(rsi)


def calculate_signal_strength(strategy_id: str, ohlcv: List[Dict], signal: Dict) -> tuple:
    """
    Calculate 0-1 confidence score calibrated from historical performance.

    Base confidence = strategy's historical win rate (from DB).
    Adjusted ±0.15 based on indicator alignment (RSI, volume, price location, trend).

    Args:
        strategy_id: The strategy that generated the signal
        ohlcv: OHLCV price data
        signal: The generated signal

    Returns:
        (confidence: float, indicators_summary: str)
    """
    if not ohlcv or len(ohlcv) < 20:
        return 0.5, "Insufficient data"

    closes = [c.get('close', c.get('yes_price', 0.5)) for c in ohlcv]
    volumes = [c.get('volume', 1000) for c in ohlcv]

    # Get base confidence from historical win rate
    win_rates = _get_strategy_win_rates()
    base_confidence = win_rates.get(strategy_id, 0.5)

    adjustments = []
    indicator_parts = []

    if base_confidence != 0.5 and strategy_id in win_rates:
        indicator_parts.append(f"Win rate: {base_confidence*100:.0f}% ({strategy_id})")

    # 1. RSI alignment (±0.05)
    try:
        rsi_values = calculate_rsi(closes)
        current_rsi = rsi_values[-1]

        if signal.get('type') == 'BUY':
            if current_rsi < 25:
                adjustments.append(0.05)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (very oversold)")
            elif current_rsi < 35:
                adjustments.append(0.03)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (oversold)")
            elif current_rsi > 60:
                adjustments.append(-0.05)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (unfavorable)")
            else:
                adjustments.append(0.0)
                indicator_parts.append(f"RSI: {current_rsi:.0f}")
        else:
            if current_rsi > 75:
                adjustments.append(0.05)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (very overbought)")
            elif current_rsi > 65:
                adjustments.append(0.03)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (overbought)")
            elif current_rsi < 40:
                adjustments.append(-0.05)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (unfavorable)")
            else:
                adjustments.append(0.0)
                indicator_parts.append(f"RSI: {current_rsi:.0f}")
    except Exception:
        indicator_parts.append("RSI: N/A")

    # 2. Volume confirmation (±0.04)
    try:
        avg_vol = np.mean(volumes[-20:]) if len(volumes) >= 20 else np.mean(volumes)
        current_vol = volumes[-1] if volumes else 1
        vol_ratio = current_vol / avg_vol if avg_vol > 0 else 1

        if vol_ratio > 2.5:
            adjustments.append(0.04)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg (strong)")
        elif vol_ratio > 1.5:
            adjustments.append(0.02)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg")
        elif vol_ratio < 0.5:
            adjustments.append(-0.03)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg (thin)")
        else:
            adjustments.append(0.0)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg")
    except Exception:
        indicator_parts.append("Volume: N/A")

    # 3. Price location (±0.04)
    try:
        recent_closes = closes[-20:]
        recent_low = min(recent_closes)
        recent_high = max(recent_closes)
        current_price = closes[-1]

        if recent_high != recent_low:
            price_pct = (current_price - recent_low) / (recent_high - recent_low)
        else:
            price_pct = 0.5

        if signal.get('type') == 'BUY':
            if price_pct < 0.20:
                adjustments.append(0.04)
                indicator_parts.append(f"Price: Near support ({price_pct*100:.0f}%)")
            elif price_pct > 0.70:
                adjustments.append(-0.04)
                indicator_parts.append(f"Price: High in range ({price_pct*100:.0f}%)")
            else:
                adjustments.append(0.0)
                indicator_parts.append(f"Price: {price_pct*100:.0f}% of range")
        else:
            if price_pct > 0.80:
                adjustments.append(0.04)
                indicator_parts.append(f"Price: Near resistance ({price_pct*100:.0f}%)")
            elif price_pct < 0.30:
                adjustments.append(-0.04)
                indicator_parts.append(f"Price: Low in range ({price_pct*100:.0f}%)")
            else:
                adjustments.append(0.0)
                indicator_parts.append(f"Price: {price_pct*100:.0f}% of range")
    except Exception:
        indicator_parts.append("Price location: N/A")

    # 4. Trend alignment (±0.03)
    try:
        if len(closes) >= 20:
            sma_10 = np.mean(closes[-10:])
            sma_20 = np.mean(closes[-20:])

            if signal.get('type') == 'BUY':
                if sma_10 > sma_20:
                    adjustments.append(0.03)
                    indicator_parts.append("Trend: Uptrend (aligned)")
                else:
                    adjustments.append(-0.02)
                    indicator_parts.append("Trend: Downtrend (counter)")
            else:
                if sma_10 < sma_20:
                    adjustments.append(0.03)
                    indicator_parts.append("Trend: Downtrend (aligned)")
                else:
                    adjustments.append(-0.02)
                    indicator_parts.append("Trend: Uptrend (counter)")
    except Exception:
        pass

    # 5. News sentiment adjustment (±0.04)
    try:
        sentiment_adj = _get_sentiment_adjustment(signal)
        if sentiment_adj != 0:
            adjustments.append(sentiment_adj)
            direction = "positive" if sentiment_adj > 0 else "negative"
            indicator_parts.append(f"News: {direction} ({sentiment_adj:+.2f})")
    except Exception:
        pass

    # Final confidence = base win rate + indicator adjustments (clamped 0.1-0.95)
    total_adjustment = sum(adjustments)
    confidence = max(0.1, min(0.95, base_confidence + total_adjustment))

    indicators_summary = "\n".join(indicator_parts)
    return confidence, indicators_summary


def _get_sentiment_adjustment(signal: dict) -> float:
    """Get news sentiment adjustment from external_data module if available."""
    try:
        from .external_data import _sentiment_scorer_instance
        if _sentiment_scorer_instance is None:
            return 0.0
        ticker = signal.get('ticker', '')
        category = signal.get('category', '')
        title = signal.get('market_title', '')
        adj = _sentiment_scorer_instance.get_sentiment_adjustment(ticker, category, title)
        # Align with signal direction
        if signal.get('type') == 'SELL':
            adj = -adj
        return adj
    except (ImportError, AttributeError):
        return 0.0


def get_signal_grade(confidence: float) -> str:
    """Convert confidence score to letter grade."""
    if confidence >= 0.85:
        return "A+"
    elif confidence >= 0.8:
        return "A"
    elif confidence >= 0.75:
        return "B+"
    elif confidence >= 0.7:
        return "B"
    elif confidence >= 0.65:
        return "C+"
    elif confidence >= 0.6:
        return "C"
    elif confidence >= 0.5:
        return "D"
    else:
        return "F"
