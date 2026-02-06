"""
Binary Market Strategies - Strategies designed for prediction markets.

Unlike stock/futures strategies, these account for:
- Prices bounded between 0 and 1 (probabilities)
- Binary settlement (market settles at $0 or $1)
- Time decay as expiry approaches
- Mean reversion toward fair probability
"""
import numpy as np
from datetime import datetime, timedelta


def probability_mispricing(closes, times, volumes, threshold=0.15):
    """
    Probability Mispricing Strategy.

    Compares current price to historical mean price for the market.
    If current price deviates significantly from the historical average,
    it may be mispriced. Trades the reversion.

    For binary markets: if a market historically trades around 0.40
    and suddenly drops to 0.20, the probability may be underpriced.
    """
    signals = []
    if len(closes) < 30:
        return signals

    position = None

    for i in range(30, len(closes)):
        # Use expanding window mean as "fair value" estimate
        hist_mean = np.mean(closes[:i])
        hist_std = np.std(closes[:i])

        if hist_std == 0:
            continue

        # Z-score of current price vs historical distribution
        z_score = (closes[i] - hist_mean) / hist_std

        # Mispriced low — probability underestimated
        if z_score < -2.0 and closes[i] > 0.05 and closes[i] < 0.90 and position != 'long':
            confidence = min(0.95, 0.70 + abs(z_score) * 0.05)
            signals.append({
                'time': times[i], 'type': 'BUY', 'price': closes[i],
                'reason': f'Probability underpriced (z={z_score:.1f}, mean={hist_mean:.2f})',
                'strategy_id': 'probability-mispricing',
                'confidence': confidence
            })
            position = 'long'

        # Mispriced high — probability overestimated
        elif z_score > 2.0 and closes[i] > 0.10 and closes[i] < 0.95 and position == 'long':
            confidence = min(0.95, 0.70 + abs(z_score) * 0.05)
            signals.append({
                'time': times[i], 'type': 'SELL', 'price': closes[i],
                'reason': f'Probability overpriced (z={z_score:.1f}, mean={hist_mean:.2f})',
                'strategy_id': 'probability-mispricing',
                'confidence': confidence
            })
            position = None

    return signals


def time_decay_convergence(closes, times, volumes, expiry_time=None):
    """
    Time Decay Convergence Strategy.

    As binary markets approach expiry, prices converge toward 0 or 1.
    This strategy identifies markets where the convergence direction
    is becoming clear (price consistently above 0.70 or below 0.30)
    and rides the convergence.
    """
    signals = []
    if len(closes) < 20:
        return signals

    position = None
    lookback = 10

    for i in range(lookback, len(closes)):
        recent = closes[i - lookback:i + 1]
        recent_mean = np.mean(recent)
        recent_trend = closes[i] - closes[i - lookback]

        # High probability convergence — market trending toward 1
        if recent_mean > 0.65 and recent_trend > 0 and closes[i] < 0.90 and position != 'long':
            # Converging toward YES settlement
            confidence = min(0.90, 0.60 + recent_mean * 0.3)
            signals.append({
                'time': times[i], 'type': 'BUY', 'price': closes[i],
                'reason': f'Converging toward YES (avg={recent_mean:.2f}, trend=+{recent_trend:.3f})',
                'strategy_id': 'time-decay',
                'confidence': confidence
            })
            position = 'long'

        # Low probability convergence — market trending toward 0
        elif recent_mean < 0.35 and recent_trend < 0 and closes[i] > 0.10 and position == 'long':
            # Converging toward NO settlement — exit long
            confidence = min(0.90, 0.60 + (1 - recent_mean) * 0.3)
            signals.append({
                'time': times[i], 'type': 'SELL', 'price': closes[i],
                'reason': f'Converging toward NO (avg={recent_mean:.2f}, trend={recent_trend:.3f})',
                'strategy_id': 'time-decay',
                'confidence': confidence
            })
            position = None

        # Also exit if price reaches extreme (likely to settle soon)
        elif position == 'long' and (closes[i] > 0.92 or closes[i] < 0.08):
            signals.append({
                'time': times[i], 'type': 'SELL', 'price': closes[i],
                'reason': f'Near settlement boundary ({closes[i]:.2f})',
                'strategy_id': 'time-decay',
                'confidence': 0.85
            })
            position = None

    return signals


def overreaction_reversion(closes, times, volumes, spike_threshold=0.08):
    """
    Overreaction Reversion Strategy.

    When a binary market price spikes sharply (e.g., news event causes
    sudden 8%+ move), the initial reaction often overshoots. This
    strategy fades the spike, expecting partial reversion.
    """
    signals = []
    if len(closes) < 10:
        return signals

    position = None

    for i in range(5, len(closes)):
        # Detect spike: large move in short period
        price_change = closes[i] - closes[i - 3]  # 3-period change
        avg_change = np.mean(np.abs(np.diff(closes[max(0, i - 20):i]))) if i > 5 else 0.01

        if avg_change == 0:
            avg_change = 0.01

        change_ratio = abs(price_change) / avg_change

        # Sharp upward spike — fade it (SELL if overshot)
        if price_change > spike_threshold and change_ratio > 3.0 and closes[i] < 0.92:
            if position != 'short_fade':
                confidence = min(0.90, 0.65 + change_ratio * 0.03)
                signals.append({
                    'time': times[i], 'type': 'SELL', 'price': closes[i],
                    'reason': f'Overreaction spike +{price_change:.3f} ({change_ratio:.1f}x avg)',
                    'strategy_id': 'overreaction-reversion',
                    'confidence': confidence
                })
                position = 'short_fade'

        # Sharp downward spike — fade it (BUY the dip)
        elif price_change < -spike_threshold and change_ratio > 3.0 and closes[i] > 0.08:
            if position != 'long':
                confidence = min(0.90, 0.65 + change_ratio * 0.03)
                signals.append({
                    'time': times[i], 'type': 'BUY', 'price': closes[i],
                    'reason': f'Overreaction dip {price_change:.3f} ({change_ratio:.1f}x avg)',
                    'strategy_id': 'overreaction-reversion',
                    'confidence': confidence
                })
                position = 'long'

        # Exit if reversion achieved (price came back 50%+ of spike)
        elif position == 'long' and i >= 2:
            entry_idx = max(0, i - 5)
            if closes[i] > closes[entry_idx] + abs(price_change) * 0.4:
                signals.append({
                    'time': times[i], 'type': 'SELL', 'price': closes[i],
                    'reason': 'Reversion target reached',
                    'strategy_id': 'overreaction-reversion',
                    'confidence': 0.75
                })
                position = None

    return signals


def spread_liquidity(closes, times, volumes, vol_threshold=2.5):
    """
    Spread/Liquidity Strategy.

    When volume spikes significantly above average in binary markets,
    it often indicates informed trading or a liquidity event.
    Trade in the direction of the price move on high volume.
    """
    signals = []
    if len(closes) < 25 or len(volumes) < 25:
        return signals

    position = None

    for i in range(20, len(closes)):
        avg_vol = np.mean(volumes[i - 20:i])
        if avg_vol == 0:
            continue

        vol_ratio = volumes[i] / avg_vol if avg_vol > 0 else 0
        price_change = closes[i] - closes[i - 1]

        # High volume + upward move — informed buying
        if vol_ratio > vol_threshold and price_change > 0.02 and closes[i] < 0.90:
            if position != 'long':
                confidence = min(0.85, 0.60 + vol_ratio * 0.04)
                signals.append({
                    'time': times[i], 'type': 'BUY', 'price': closes[i],
                    'reason': f'High volume buying ({vol_ratio:.1f}x avg, +{price_change:.3f})',
                    'strategy_id': 'spread-liquidity',
                    'confidence': confidence
                })
                position = 'long'

        # High volume + downward move — informed selling
        elif vol_ratio > vol_threshold and price_change < -0.02 and closes[i] > 0.10:
            if position == 'long':
                confidence = min(0.85, 0.60 + vol_ratio * 0.04)
                signals.append({
                    'time': times[i], 'type': 'SELL', 'price': closes[i],
                    'reason': f'High volume selling ({vol_ratio:.1f}x avg, {price_change:.3f})',
                    'strategy_id': 'spread-liquidity',
                    'confidence': confidence
                })
                position = None

    return signals


# Registry of all binary strategies
BINARY_STRATEGIES = {
    'probability-mispricing': probability_mispricing,
    'time-decay': time_decay_convergence,
    'overreaction-reversion': overreaction_reversion,
    'spread-liquidity': spread_liquidity,
}

BINARY_STRATEGY_NAMES = {
    'probability-mispricing': 'Probability Mispricing',
    'time-decay': 'Time Decay Convergence',
    'overreaction-reversion': 'Overreaction Reversion',
    'spread-liquidity': 'Spread/Liquidity',
}

BINARY_STRATEGY_TYPES = {
    'probability-mispricing': 'probability',
    'time-decay': 'convergence',
    'overreaction-reversion': 'mean-reversion',
    'spread-liquidity': 'volume',
}


def run_binary_strategies(closes, times, volumes):
    """Run all binary strategies and return combined signals."""
    all_signals = []
    for strategy_id, strategy_func in BINARY_STRATEGIES.items():
        try:
            signals = strategy_func(closes, times, volumes)
            all_signals.extend(signals)
        except Exception as e:
            print(f"[BinaryStrategies] Error in {strategy_id}: {e}")
    return all_signals
