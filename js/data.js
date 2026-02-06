/* ===========================================
   Kalshi Dashboard - Static Configuration
   Strategy metadata and descriptions only.
   All performance data comes from real APIs.
   =========================================== */

// Strategy metadata (descriptions, categories - NOT performance numbers)
const STRATEGIES_DATA = [
  {
    id: 'vwap-reversion',
    name: 'VWAP Reversion',
    type: 'mean-reversion',
    description: 'Trades mean reversion to VWAP. Enters when price deviates significantly from VWAP with volume confirmation, expecting return to fair value.',
    preferredCategories: ['Indices', 'Stocks', 'Commodities'],
    optimalTimeframes: ['15m', '1h']
  },
  {
    id: 'pairs-arbitrage',
    name: 'Pairs Arbitrage',
    type: 'arbitrage',
    description: 'Trades spread between correlated markets or related contracts. Enters when spread deviates from historical mean, expecting convergence.',
    preferredCategories: ['Indices', 'Economics', 'Crypto'],
    optimalTimeframes: ['1h', '4h', '24h']
  },
  {
    id: 'mean-reversion-bands',
    name: 'Bollinger Band Mean Reversion',
    type: 'mean-reversion',
    description: 'Trades price returning to the mean after touching Bollinger Bands. Enters long at lower band, short at upper band with tight profit targets.',
    preferredCategories: ['Indices', 'Stocks', 'Economics'],
    optimalTimeframes: ['15m', '1h']
  },
  {
    id: 'scalping-spread',
    name: 'Scalping Spread',
    type: 'scalping',
    description: 'Captures small bid-ask spread movements in highly liquid markets. Uses tight stops and quick profit targets for high-frequency trading.',
    preferredCategories: ['Indices', 'Politics', 'Weather'],
    optimalTimeframes: ['5m', '15m']
  },
  {
    id: 'rsi-divergence',
    name: 'RSI Divergence',
    type: 'mean-reversion',
    description: 'Identifies divergences between price and RSI momentum. Bullish divergence signals buy; bearish divergence signals sell.',
    preferredCategories: ['Indices', 'Crypto', 'Economics'],
    optimalTimeframes: ['1h', '4h']
  },
  {
    id: 'volume-spike',
    name: 'Volume Spike Reversal',
    type: 'volume',
    description: 'Detects unusual volume spikes that often precede price reversals. Enters counter-trend positions when volume exceeds 3x average.',
    preferredCategories: ['Crypto', 'Indices', 'Commodities'],
    optimalTimeframes: ['1h', '4h']
  },
  {
    id: 'news-momentum',
    name: 'News Momentum',
    type: 'momentum',
    description: 'Captures price momentum following significant events. Enters when sudden price moves occur with high volume.',
    preferredCategories: ['Politics', 'Economics', 'Weather'],
    optimalTimeframes: ['5m', '15m', '1h']
  },
  {
    id: 'momentum-breakout',
    name: 'Momentum Breakout',
    type: 'momentum',
    description: 'Identifies strong price momentum and enters when price breaks above recent highs with volume confirmation.',
    preferredCategories: ['Indices', 'Crypto', 'Stocks'],
    optimalTimeframes: ['4h', '24h']
  },
  {
    id: 'trend-following-ema',
    name: 'Trend Following EMA',
    type: 'trend',
    description: 'Classic EMA crossover strategy using 12/26 EMAs. Enters on golden cross, exits on death cross.',
    preferredCategories: ['Indices', 'Economics', 'Stocks'],
    optimalTimeframes: ['4h', '24h']
  },
  {
    id: 'breakout-consolidation',
    name: 'Breakout Consolidation',
    type: 'breakout',
    description: 'Identifies tight consolidation ranges and trades the breakout with increased volume.',
    preferredCategories: ['Crypto', 'Indices', 'Tech'],
    optimalTimeframes: ['1h', '4h']
  }
];

// Export for global access (used as fallback config only)
window.STRATEGIES_DATA = STRATEGIES_DATA;
