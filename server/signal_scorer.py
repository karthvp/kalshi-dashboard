"""
Signal Strength Calculator - Extracts confidence scores from strategy indicators.
High confidence means multiple indicators align.
"""
import numpy as np
from typing import List, Dict


def calculate_rsi(prices: List[float], period: int = 14) -> List[float]:
    """Calculate RSI indicator."""
    if len(prices) < period + 1:
        return [50.0] * len(prices)

    deltas = np.diff(prices)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)

    avg_gain = np.convolve(gains, np.ones(period)/period, mode='valid')
    avg_loss = np.convolve(losses, np.ones(period)/period, mode='valid')

    # Avoid division by zero
    rs = np.divide(avg_gain, avg_loss, where=avg_loss != 0, out=np.ones_like(avg_gain))
    rsi = 100 - (100 / (1 + rs))

    # Pad to match input length
    padding = [50.0] * (len(prices) - len(rsi))
    return padding + list(rsi)


def calculate_signal_strength(strategy_id: str, ohlcv: List[Dict], signal: Dict) -> tuple:
    """
    Calculate 0-1 confidence score based on strategy indicators.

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

    factors = []
    indicator_parts = []

    # 1. RSI Factor (oversold = stronger buy signal)
    try:
        rsi_values = calculate_rsi(closes)
        current_rsi = rsi_values[-1]

        if signal.get('type') == 'BUY':
            if current_rsi < 25:
                factors.append(0.95)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (very oversold)")
            elif current_rsi < 30:
                factors.append(0.85)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (oversold)")
            elif current_rsi < 40:
                factors.append(0.7)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (low)")
            else:
                factors.append(0.4)
                indicator_parts.append(f"RSI: {current_rsi:.0f}")
        else:  # SELL signal
            if current_rsi > 75:
                factors.append(0.95)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (very overbought)")
            elif current_rsi > 70:
                factors.append(0.85)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (overbought)")
            elif current_rsi > 60:
                factors.append(0.7)
                indicator_parts.append(f"RSI: {current_rsi:.0f} (high)")
            else:
                factors.append(0.4)
                indicator_parts.append(f"RSI: {current_rsi:.0f}")
    except Exception:
        factors.append(0.5)
        indicator_parts.append("RSI: N/A")

    # 2. Volume Confirmation Factor
    try:
        recent_volumes = volumes[-20:]
        avg_vol = np.mean(recent_volumes) if recent_volumes else 1
        current_vol = volumes[-1] if volumes else 1
        vol_ratio = current_vol / avg_vol if avg_vol > 0 else 1

        if vol_ratio > 3.0:
            factors.append(0.95)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg (spike)")
        elif vol_ratio > 2.0:
            factors.append(0.85)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg (high)")
        elif vol_ratio > 1.5:
            factors.append(0.7)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg")
        elif vol_ratio > 1.0:
            factors.append(0.55)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg")
        else:
            factors.append(0.4)
            indicator_parts.append(f"Volume: {vol_ratio:.1f}x avg (low)")
    except Exception:
        factors.append(0.5)
        indicator_parts.append("Volume: N/A")

    # 3. Price Location Factor (near support/resistance)
    try:
        recent_closes = closes[-20:]
        recent_low = min(recent_closes)
        recent_high = max(recent_closes)
        current_price = closes[-1]

        if recent_high != recent_low:
            price_position = (current_price - recent_low) / (recent_high - recent_low)
        else:
            price_position = 0.5

        if signal.get('type') == 'BUY':
            # For buys, lower price position is better
            if price_position < 0.15:
                factors.append(0.95)
                indicator_parts.append(f"Price: Near support ({price_position*100:.0f}% of range)")
            elif price_position < 0.25:
                factors.append(0.8)
                indicator_parts.append(f"Price: Low in range ({price_position*100:.0f}%)")
            elif price_position < 0.4:
                factors.append(0.65)
                indicator_parts.append(f"Price: Below mid ({price_position*100:.0f}%)")
            else:
                factors.append(0.4)
                indicator_parts.append(f"Price: {price_position*100:.0f}% of range")
        else:  # SELL signal
            if price_position > 0.85:
                factors.append(0.95)
                indicator_parts.append(f"Price: Near resistance ({price_position*100:.0f}%)")
            elif price_position > 0.75:
                factors.append(0.8)
                indicator_parts.append(f"Price: High in range ({price_position*100:.0f}%)")
            elif price_position > 0.6:
                factors.append(0.65)
                indicator_parts.append(f"Price: Above mid ({price_position*100:.0f}%)")
            else:
                factors.append(0.4)
                indicator_parts.append(f"Price: {price_position*100:.0f}% of range")
    except Exception:
        factors.append(0.5)
        indicator_parts.append("Price location: N/A")

    # 4. Trend Alignment Factor
    try:
        if len(closes) >= 20:
            sma_10 = np.mean(closes[-10:])
            sma_20 = np.mean(closes[-20:])

            if signal.get('type') == 'BUY':
                # Buy in uptrend or at reversal point
                if sma_10 > sma_20:
                    factors.append(0.75)
                    indicator_parts.append("Trend: Uptrend (aligned)")
                else:
                    factors.append(0.6)
                    indicator_parts.append("Trend: Downtrend (counter)")
            else:
                if sma_10 < sma_20:
                    factors.append(0.75)
                    indicator_parts.append("Trend: Downtrend (aligned)")
                else:
                    factors.append(0.6)
                    indicator_parts.append("Trend: Uptrend (counter)")
    except Exception:
        factors.append(0.5)

    # Calculate weighted average confidence
    confidence = sum(factors) / len(factors) if factors else 0.5

    # Apply strategy-specific bonus
    strategy_bonuses = {
        'vwap-reversion': 0.05,  # VWAP is reliable
        'rsi-divergence': 0.05,  # Divergences are strong signals
        'momentum-breakout': 0.0,  # Breakouts can be false
        'volume-spike': 0.03,  # Volume spikes are meaningful
        'mean-reversion-bands': 0.03,
        'pairs-arbitrage': 0.05,
    }
    bonus = strategy_bonuses.get(strategy_id, 0)
    confidence = min(1.0, confidence + bonus)

    indicators_summary = "\n".join(indicator_parts)

    return confidence, indicators_summary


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
