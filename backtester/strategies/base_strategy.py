"""
Base Strategy Class - All strategies inherit from this
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class Signal(Enum):
    """Trading signal types."""
    NONE = 0
    BUY = 1
    SELL = -1


@dataclass
class Trade:
    """Represents a single trade."""
    entry_time: str
    entry_price: float
    direction: str  # 'long' or 'short'
    quantity: int
    exit_time: Optional[str] = None
    exit_price: Optional[float] = None
    pnl: Optional[float] = None
    exit_reason: Optional[str] = None


class BaseStrategy(ABC):
    """
    Abstract base class for all trading strategies.

    Subclasses must implement:
    - generate_signal(): Returns trading signal based on current data
    - get_exit_signal(): Returns exit signal for open positions
    """

    # Class attributes to be overridden by subclasses
    name: str = "Base Strategy"
    strategy_id: str = "base-strategy"
    strategy_type: str = "unknown"
    description: str = "Base strategy class"

    # Market preferences
    preferred_categories: List[str] = []
    optimal_timeframes: List[str] = []

    # Default parameters
    default_params: Dict = {}

    def __init__(self, params: Dict = None):
        """Initialize strategy with optional parameter overrides."""
        self.params = {**self.default_params, **(params or {})}
        self.position = None  # Current open position
        self.trades: List[Trade] = []
        self.data_history: List[Dict] = []
        self._indicators: Dict = {}

    @abstractmethod
    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        """
        Generate trading signal based on current candle and history.

        Args:
            candle: Current OHLCV candle
            history: List of previous candles

        Returns:
            Signal enum (BUY, SELL, or NONE)
        """
        pass

    @abstractmethod
    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        """
        Determine if position should be exited.

        Args:
            candle: Current candle
            position: Current open position
            history: Price history

        Returns:
            Tuple of (should_exit: bool, reason: str)
        """
        pass

    def calculate_indicators(self, history: List[Dict]) -> Dict:
        """
        Calculate technical indicators from price history.
        Override in subclasses for strategy-specific indicators.
        """
        if len(history) < 2:
            return {}

        closes = [c['close'] for c in history]
        highs = [c['high'] for c in history]
        lows = [c['low'] for c in history]
        volumes = [c.get('volume', 0) for c in history]

        indicators = {
            'sma_20': self._sma(closes, 20),
            'sma_50': self._sma(closes, 50),
            'ema_12': self._ema(closes, 12),
            'ema_26': self._ema(closes, 26),
            'rsi': self._rsi(closes, 14),
            'atr': self._atr(highs, lows, closes, 14),
            'volume_sma': self._sma(volumes, 20),
            'highest_20': max(highs[-20:]) if len(highs) >= 20 else max(highs),
            'lowest_20': min(lows[-20:]) if len(lows) >= 20 else min(lows),
        }

        # Bollinger Bands
        bb = self._bollinger_bands(closes, 20, 2)
        indicators.update(bb)

        self._indicators = indicators
        return indicators

    # Technical indicator calculations

    def _sma(self, data: List[float], period: int) -> Optional[float]:
        """Simple Moving Average."""
        if len(data) < period:
            return None
        return sum(data[-period:]) / period

    def _ema(self, data: List[float], period: int) -> Optional[float]:
        """Exponential Moving Average."""
        if len(data) < period:
            return None
        multiplier = 2 / (period + 1)
        ema = data[0]
        for price in data[1:]:
            ema = (price * multiplier) + (ema * (1 - multiplier))
        return ema

    def _rsi(self, data: List[float], period: int = 14) -> Optional[float]:
        """Relative Strength Index."""
        if len(data) < period + 1:
            return None

        deltas = [data[i] - data[i-1] for i in range(1, len(data))]
        gains = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]

        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period

        if avg_loss == 0:
            return 100
        rs = avg_gain / avg_loss
        return 100 - (100 / (1 + rs))

    def _atr(self, highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> Optional[float]:
        """Average True Range."""
        if len(highs) < period + 1:
            return None

        true_ranges = []
        for i in range(1, len(highs)):
            tr = max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i-1]),
                abs(lows[i] - closes[i-1])
            )
            true_ranges.append(tr)

        return sum(true_ranges[-period:]) / period

    def _bollinger_bands(self, data: List[float], period: int = 20, std_dev: float = 2) -> Dict:
        """Bollinger Bands."""
        if len(data) < period:
            return {'bb_upper': None, 'bb_middle': None, 'bb_lower': None}

        sma = sum(data[-period:]) / period
        variance = sum((x - sma) ** 2 for x in data[-period:]) / period
        std = variance ** 0.5

        return {
            'bb_upper': sma + (std * std_dev),
            'bb_middle': sma,
            'bb_lower': sma - (std * std_dev)
        }

    def _vwap(self, highs: List[float], lows: List[float], closes: List[float], volumes: List[float]) -> Optional[float]:
        """Volume Weighted Average Price."""
        if not volumes or sum(volumes) == 0:
            return None

        typical_prices = [(h + l + c) / 3 for h, l, c in zip(highs, lows, closes)]
        vwap = sum(tp * v for tp, v in zip(typical_prices, volumes)) / sum(volumes)
        return vwap

    # Strategy metadata

    def get_info(self) -> Dict:
        """Return strategy information for dashboard."""
        return {
            'id': self.strategy_id,
            'name': self.name,
            'type': self.strategy_type,
            'description': self.description,
            'parameters': self.params,
            'preferredCategories': self.preferred_categories,
            'optimalTimeframes': self.optimal_timeframes,
        }

    def reset(self):
        """Reset strategy state for new backtest."""
        self.position = None
        self.trades = []
        self.data_history = []
        self._indicators = {}
