# Trading Strategies
from .base_strategy import BaseStrategy, Signal, Trade
from .momentum_breakout import MomentumBreakoutStrategy
from .volume_spike import VolumeSpikeStrategy
from .mean_reversion_bands import MeanReversionBandsStrategy
from .trend_following_ema import TrendFollowingEMAStrategy
from .scalping_spread import ScalpingSpreadStrategy
from .breakout_consolidation import BreakoutConsolidationStrategy
from .rsi_divergence import RSIDivergenceStrategy
from .vwap_reversion import VWAPReversionStrategy
from .news_momentum import NewsMomentumStrategy
from .pairs_arbitrage import PairsArbitrageStrategy

ALL_STRATEGIES = [
    MomentumBreakoutStrategy,
    VolumeSpikeStrategy,
    MeanReversionBandsStrategy,
    TrendFollowingEMAStrategy,
    ScalpingSpreadStrategy,
    BreakoutConsolidationStrategy,
    RSIDivergenceStrategy,
    VWAPReversionStrategy,
    NewsMomentumStrategy,
    PairsArbitrageStrategy,
]

STRATEGY_MAP = {cls.strategy_id: cls for cls in ALL_STRATEGIES}

__all__ = [
    'BaseStrategy',
    'Signal',
    'Trade',
    'ALL_STRATEGIES',
    'STRATEGY_MAP',
    'MomentumBreakoutStrategy',
    'VolumeSpikeStrategy',
    'MeanReversionBandsStrategy',
    'TrendFollowingEMAStrategy',
    'ScalpingSpreadStrategy',
    'BreakoutConsolidationStrategy',
    'RSIDivergenceStrategy',
    'VWAPReversionStrategy',
    'NewsMomentumStrategy',
    'PairsArbitrageStrategy',
]
