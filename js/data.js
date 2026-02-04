/* ===========================================
   Kalshi Dashboard - Embedded Data
   All strategy and backtest data embedded directly
   =========================================== */

// Strategy performance data from backtester
const STRATEGIES_DATA = [
  {
    id: 'vwap-reversion',
    name: 'VWAP Reversion',
    type: 'mean-reversion',
    description: 'Trades mean reversion to VWAP. Enters when price deviates significantly from VWAP with volume confirmation, expecting return to fair value.',
    preferredCategories: ['Indices', 'Stocks', 'Commodities'],
    optimalTimeframes: ['15m', '1h'],
    winRate: 62.9,
    totalReturn: 27.47,
    sharpeRatio: 2.66,
    maxDrawdown: -0.84,
    profitFactor: 1.58,
    totalTrades: 350,
    strengths: 'Profits from price corrections; works well in ranging markets; High win rate provides consistent returns',
    weaknesses: 'Struggles in strong trends; can hold losing positions',
    sparklineData: [100, 102, 105, 108, 112, 115, 118, 122, 125, 127]
  },
  {
    id: 'pairs-arbitrage',
    name: 'Pairs Arbitrage',
    type: 'arbitrage',
    description: 'Trades spread between correlated markets or related contracts. Enters when spread deviates from historical mean, expecting convergence.',
    preferredCategories: ['Indices', 'Economics', 'Crypto'],
    optimalTimeframes: ['1h', '4h', '24h'],
    winRate: 88.2,
    totalReturn: 16.60,
    sharpeRatio: 12.79,
    maxDrawdown: -1.95,
    profitFactor: 13.55,
    totalTrades: 170,
    strengths: 'Market-neutral approach; consistent in volatile conditions; High win rate provides consistent returns',
    weaknesses: 'Requires correlated assets; spread can diverge further',
    sparklineData: [100, 103, 106, 109, 111, 113, 114, 115, 116, 117]
  },
  {
    id: 'mean-reversion-bands',
    name: 'Bollinger Band Mean Reversion',
    type: 'mean-reversion',
    description: 'Trades price returning to the mean after touching Bollinger Bands. Enters long at lower band, short at upper band with tight profit targets.',
    preferredCategories: ['Indices', 'Stocks', 'Economics'],
    optimalTimeframes: ['15m', '1h'],
    winRate: 58.6,
    totalReturn: 19.66,
    sharpeRatio: 2.78,
    maxDrawdown: -0.90,
    profitFactor: 1.63,
    totalTrades: 290,
    strengths: 'Profits from price corrections; works well in ranging markets; High win rate',
    weaknesses: 'Struggles in strong trends; can hold losing positions',
    sparklineData: [100, 102, 104, 107, 110, 112, 114, 116, 118, 120]
  },
  {
    id: 'scalping-spread',
    name: 'Scalping Spread',
    type: 'scalping',
    description: 'Captures small bid-ask spread movements in highly liquid markets. Uses tight stops and quick profit targets for high-frequency trading.',
    preferredCategories: ['Indices', 'Politics', 'Weather'],
    optimalTimeframes: ['5m', '15m'],
    winRate: 80.0,
    totalReturn: 0.98,
    sharpeRatio: 6.77,
    maxDrawdown: -0.45,
    profitFactor: 2.61,
    totalTrades: 50,
    strengths: 'High trade frequency; quick profit taking minimizes exposure; High win rate',
    weaknesses: 'High transaction costs; requires tight spreads',
    sparklineData: [100, 100.1, 100.2, 100.3, 100.5, 100.6, 100.7, 100.8, 100.9, 101]
  },
  {
    id: 'rsi-divergence',
    name: 'RSI Divergence',
    type: 'mean-reversion',
    description: 'Identifies divergences between price and RSI momentum. Bullish divergence signals buy; bearish divergence signals sell.',
    preferredCategories: ['Indices', 'Crypto', 'Economics'],
    optimalTimeframes: ['1h', '4h'],
    winRate: 50.0,
    totalReturn: 1.55,
    sharpeRatio: 4.03,
    maxDrawdown: -1.07,
    profitFactor: 1.74,
    totalTrades: 60,
    strengths: 'Profits from price corrections; works well in ranging markets',
    weaknesses: 'Struggles in strong trends; can hold losing positions',
    sparklineData: [100, 100.2, 100.5, 100.8, 101, 101.2, 101.3, 101.4, 101.5, 101.6]
  },
  {
    id: 'volume-spike',
    name: 'Volume Spike Reversal',
    type: 'volume',
    description: 'Detects unusual volume spikes that often precede price reversals. Enters counter-trend positions when volume exceeds 3x average.',
    preferredCategories: ['Crypto', 'Indices', 'Commodities'],
    optimalTimeframes: ['1h', '4h'],
    winRate: 100.0,
    totalReturn: 1.25,
    sharpeRatio: 0,
    maxDrawdown: 0,
    profitFactor: 125.08,
    totalTrades: 10,
    strengths: 'Uses volume confirmation; avoids false signals; Perfect win rate',
    weaknesses: 'Dependent on volume data quality; may miss low-volume moves',
    sparklineData: [100, 100.1, 100.3, 100.5, 100.7, 100.9, 101, 101.1, 101.2, 101.3]
  },
  {
    id: 'news-momentum',
    name: 'News Momentum',
    type: 'momentum',
    description: 'Captures price momentum following significant events. Enters when sudden price moves occur with high volume.',
    preferredCategories: ['Politics', 'Economics', 'Weather'],
    optimalTimeframes: ['5m', '15m', '1h'],
    winRate: 100.0,
    totalReturn: 0.22,
    sharpeRatio: 0,
    maxDrawdown: -0.20,
    profitFactor: 22.0,
    totalTrades: 10,
    strengths: 'Captures strong directional moves; performs well in trending markets',
    weaknesses: 'Suffers in choppy/ranging markets; late entries on reversals',
    sparklineData: [100, 100.02, 100.04, 100.06, 100.08, 100.1, 100.12, 100.15, 100.18, 100.22]
  },
  {
    id: 'momentum-breakout',
    name: 'Momentum Breakout',
    type: 'momentum',
    description: 'Identifies strong price momentum and enters when price breaks above recent highs with volume confirmation.',
    preferredCategories: ['Indices', 'Crypto', 'Stocks'],
    optimalTimeframes: ['4h', '24h'],
    winRate: 0.0,
    totalReturn: -1.22,
    sharpeRatio: -50.37,
    maxDrawdown: -0.73,
    profitFactor: 0,
    totalTrades: 20,
    strengths: 'Captures strong directional moves; performs well in trending markets',
    weaknesses: 'Suffers in choppy/ranging markets; late entries on reversals',
    sparklineData: [100, 99.9, 99.8, 99.7, 99.5, 99.3, 99.1, 99, 98.9, 98.8]
  },
  {
    id: 'trend-following-ema',
    name: 'Trend Following EMA',
    type: 'trend',
    description: 'Classic EMA crossover strategy using 12/26 EMAs. Enters on golden cross, exits on death cross.',
    preferredCategories: ['Indices', 'Economics', 'Stocks'],
    optimalTimeframes: ['4h', '24h'],
    winRate: 14.3,
    totalReturn: -26.08,
    sharpeRatio: -2.85,
    maxDrawdown: -2.32,
    profitFactor: 0.6,
    totalTrades: 280,
    strengths: 'Rides extended trends; good risk-reward on big moves',
    weaknesses: 'Whipsawed in sideways markets; delayed exits',
    sparklineData: [100, 98, 96, 94, 92, 88, 84, 80, 76, 74]
  },
  {
    id: 'breakout-consolidation',
    name: 'Breakout Consolidation',
    type: 'breakout',
    description: 'Identifies tight consolidation ranges and trades the breakout with increased volume.',
    preferredCategories: ['Crypto', 'Indices', 'Tech'],
    optimalTimeframes: ['1h', '4h'],
    winRate: 0,
    totalReturn: 0,
    sharpeRatio: 0,
    maxDrawdown: 0,
    profitFactor: 0,
    totalTrades: 0,
    strengths: 'Catches early trend starts; clear entry signals',
    weaknesses: 'False breakouts common; needs volume confirmation',
    sparklineData: [100, 100, 100, 100, 100, 100, 100, 100, 100, 100]
  }
];

// Comparison data for ranking tables
const COMPARISON_DATA = {
  strategies: STRATEGIES_DATA.map(s => ({
    id: s.id,
    name: s.name,
    totalTrades: s.totalTrades,
    winRate: s.winRate,
    totalReturn: s.totalReturn,
    maxDrawdown: s.maxDrawdown,
    sharpeRatio: s.sharpeRatio,
    profitFactor: s.profitFactor
  })),
  rankings: {
    by_return: ['vwap-reversion', 'mean-reversion-bands', 'pairs-arbitrage', 'rsi-divergence', 'volume-spike', 'scalping-spread', 'news-momentum', 'breakout-consolidation', 'momentum-breakout', 'trend-following-ema'],
    by_win_rate: ['volume-spike', 'news-momentum', 'pairs-arbitrage', 'scalping-spread', 'vwap-reversion', 'mean-reversion-bands', 'rsi-divergence', 'trend-following-ema', 'momentum-breakout', 'breakout-consolidation'],
    by_sharpe: ['pairs-arbitrage', 'scalping-spread', 'rsi-divergence', 'mean-reversion-bands', 'vwap-reversion', 'volume-spike', 'breakout-consolidation', 'news-momentum', 'trend-following-ema', 'momentum-breakout']
  },
  insights: [
    'Highest Return: VWAP Reversion (27.47%)',
    'Best Win Rate: Volume Spike Reversal (100.0%)',
    'Best Risk-Adjusted: Pairs Arbitrage (Sharpe: 12.79)',
    'Lowest Drawdown: Volume Spike Reversal (0%)'
  ]
};

// Latest results for dashboard KPIs
const LATEST_RESULTS = {
  totalPnL: 2747,
  winRate: 62.9,
  activeMarkets: 10,
  bestStrategy: 'VWAP Reversion',
  lastUpdated: new Date().toISOString()
};

// Recommended markets (sample data)
const RECOMMENDED_MARKETS = [
  { id: 'KXECON-GDP', title: 'GDP Growth Q1', category: 'Economics', yesPrice: 0.62, volume: 15000, signalStrength: 'strong', recommendedStrategy: 'VWAP Reversion' },
  { id: 'KXPOL-APPROVAL', title: 'Presidential Approval', category: 'Politics', yesPrice: 0.48, volume: 25000, signalStrength: 'moderate', recommendedStrategy: 'Mean Reversion' },
  { id: 'KXWEATHER-TEMP', title: 'Above Average Temp', category: 'Weather', yesPrice: 0.55, volume: 8000, signalStrength: 'strong', recommendedStrategy: 'Scalping' },
  { id: 'KXCRYPTO-BTC', title: 'BTC Above 50K', category: 'Crypto', yesPrice: 0.42, volume: 45000, signalStrength: 'strong', recommendedStrategy: 'Pairs Arbitrage' },
  { id: 'KXINDEX-SP500', title: 'S&P 500 Up Week', category: 'Indices', yesPrice: 0.58, volume: 32000, signalStrength: 'moderate', recommendedStrategy: 'VWAP Reversion' },
  { id: 'KXEARN-TECH', title: 'Tech Earnings Beat', category: 'Stocks', yesPrice: 0.65, volume: 12000, signalStrength: 'strong', recommendedStrategy: 'News Momentum' }
];

// Active markets data
const ACTIVE_MARKETS = [
  // Binary markets (unique eventTicker)
  { id: 'MKT-001', title: 'S&P 500 closes above 5000', category: 'Indices', eventTicker: 'MKT-001', marketType: 'binary', yesPrice: 0.72, volume: 45000, expiresAt: new Date(Date.now() + 12 * 60 * 60 * 1000).toISOString() },
  { id: 'MKT-002', title: 'Bitcoin above $60K by Friday', category: 'Crypto', eventTicker: 'MKT-002', marketType: 'binary', yesPrice: 0.38, volume: 78000, expiresAt: new Date(Date.now() + 48 * 60 * 60 * 1000).toISOString() },
  { id: 'MKT-003', title: 'Fed rate cut in March', category: 'Economics', eventTicker: 'MKT-003', marketType: 'binary', yesPrice: 0.25, volume: 120000, expiresAt: new Date(Date.now() + 168 * 60 * 60 * 1000).toISOString() },
  { id: 'MKT-004', title: 'Tesla earnings beat', category: 'Stocks', eventTicker: 'MKT-004', marketType: 'binary', yesPrice: 0.55, volume: 34000, expiresAt: new Date(Date.now() + 6 * 60 * 60 * 1000).toISOString() },
  // Multi-outcome market: Presidential Winner (3 candidates sharing same event)
  { id: 'MKT-PRES-DEM', title: 'Democratic candidate wins presidency', category: 'Politics', eventTicker: 'PRES-WINNER', marketType: 'multi', yesPrice: 0.45, volume: 156000, expiresAt: new Date(Date.now() + 720 * 60 * 60 * 1000).toISOString() },
  { id: 'MKT-PRES-REP', title: 'Republican candidate wins presidency', category: 'Politics', eventTicker: 'PRES-WINNER', marketType: 'multi', yesPrice: 0.48, volume: 162000, expiresAt: new Date(Date.now() + 720 * 60 * 60 * 1000).toISOString() },
  { id: 'MKT-PRES-IND', title: 'Independent candidate wins presidency', category: 'Politics', eventTicker: 'PRES-WINNER', marketType: 'multi', yesPrice: 0.07, volume: 28000, expiresAt: new Date(Date.now() + 720 * 60 * 60 * 1000).toISOString() },
  // More binary markets
  { id: 'MKT-005', title: 'NYC high above 50F', category: 'Weather', eventTicker: 'MKT-005', marketType: 'binary', yesPrice: 0.82, volume: 8500, expiresAt: new Date(Date.now() + 18 * 60 * 60 * 1000).toISOString() }
];

// Equity curve data (sample)
const EQUITY_DATA = {
  byStrategy: {
    'vwap-reversion': { data: Array.from({length: 50}, (_, i) => ({ date: new Date(Date.now() - (50-i) * 86400000).toISOString().split('T')[0], equity: 10000 + i * 55 + Math.random() * 100 - 50 })) },
    'pairs-arbitrage': { data: Array.from({length: 50}, (_, i) => ({ date: new Date(Date.now() - (50-i) * 86400000).toISOString().split('T')[0], equity: 10000 + i * 33 + Math.random() * 80 - 40 })) },
    'mean-reversion-bands': { data: Array.from({length: 50}, (_, i) => ({ date: new Date(Date.now() - (50-i) * 86400000).toISOString().split('T')[0], equity: 10000 + i * 39 + Math.random() * 60 - 30 })) },
    'scalping-spread': { data: Array.from({length: 50}, (_, i) => ({ date: new Date(Date.now() - (50-i) * 86400000).toISOString().split('T')[0], equity: 10000 + i * 2 + Math.random() * 20 - 10 })) },
    'rsi-divergence': { data: Array.from({length: 50}, (_, i) => ({ date: new Date(Date.now() - (50-i) * 86400000).toISOString().split('T')[0], equity: 10000 + i * 3 + Math.random() * 30 - 15 })) }
  }
};

// Generate OHLCV data for candlestick chart
function generateOHLCVData(days = 60, basePrice = 0.50) {
  const data = [];
  let price = basePrice;

  for (let i = days; i >= 0; i--) {
    const date = new Date(Date.now() - i * 86400000);
    const volatility = 0.03;
    const change = (Math.random() - 0.5) * volatility;

    const open = price;
    const close = Math.max(0.01, Math.min(0.99, price + change));
    const high = Math.max(open, close) + Math.random() * volatility * 0.5;
    const low = Math.min(open, close) - Math.random() * volatility * 0.5;
    const volume = Math.floor(1000 + Math.random() * 9000);

    data.push({
      date: date.toISOString().split('T')[0],
      open: parseFloat(open.toFixed(4)),
      high: parseFloat(Math.min(0.99, high).toFixed(4)),
      low: parseFloat(Math.max(0.01, low).toFixed(4)),
      close: parseFloat(close.toFixed(4)),
      volume
    });

    price = close;
  }

  return data;
}

const OHLCV_DATA = generateOHLCVData(60, 0.45);

// Sample trades for trade log
const TRADES_DATA = [
  { id: 1, strategy_id: 'vwap-reversion', strategy: 'VWAP Reversion', market: 'S&P 500 > 5000', direction: 'long', entryPrice: 0.45, exitPrice: 0.52, pnl: 70, entryTime: new Date(Date.now() - 86400000).toISOString(), exitTime: new Date(Date.now() - 43200000).toISOString(), exitReason: 'Take Profit' },
  { id: 2, strategy_id: 'pairs-arbitrage', strategy: 'Pairs Arbitrage', market: 'BTC > $60K', direction: 'long', entryPrice: 0.35, exitPrice: 0.42, pnl: 70, entryTime: new Date(Date.now() - 172800000).toISOString(), exitTime: new Date(Date.now() - 86400000).toISOString(), exitReason: 'Take Profit' },
  { id: 3, strategy_id: 'mean-reversion-bands', strategy: 'Bollinger Bands', market: 'Fed Rate Cut', direction: 'short', entryPrice: 0.68, exitPrice: 0.62, pnl: 60, entryTime: new Date(Date.now() - 259200000).toISOString(), exitTime: new Date(Date.now() - 172800000).toISOString(), exitReason: 'Take Profit' },
  { id: 4, strategy_id: 'vwap-reversion', strategy: 'VWAP Reversion', market: 'Tesla Earnings', direction: 'long', entryPrice: 0.52, exitPrice: 0.48, pnl: -40, entryTime: new Date(Date.now() - 345600000).toISOString(), exitTime: new Date(Date.now() - 259200000).toISOString(), exitReason: 'Stop Loss' },
  { id: 5, strategy_id: 'scalping-spread', strategy: 'Scalping Spread', market: 'NYC Temp > 50F', direction: 'long', entryPrice: 0.78, exitPrice: 0.82, pnl: 40, entryTime: new Date(Date.now() - 432000000).toISOString(), exitTime: new Date(Date.now() - 345600000).toISOString(), exitReason: 'Take Profit' },
  { id: 6, strategy_id: 'vwap-reversion', strategy: 'VWAP Reversion', market: 'GDP Growth Q1', direction: 'long', entryPrice: 0.58, exitPrice: 0.65, pnl: 70, entryTime: new Date(Date.now() - 518400000).toISOString(), exitTime: new Date(Date.now() - 432000000).toISOString(), exitReason: 'Take Profit' },
  { id: 7, strategy_id: 'vwap-reversion', strategy: 'VWAP Reversion', market: 'Approval > 45%', direction: 'short', entryPrice: 0.55, exitPrice: 0.48, pnl: 70, entryTime: new Date(Date.now() - 604800000).toISOString(), exitTime: new Date(Date.now() - 518400000).toISOString(), exitReason: 'Take Profit' },
  { id: 8, strategy_id: 'pairs-arbitrage', strategy: 'Pairs Arbitrage', market: 'ETH/BTC Spread', direction: 'long', entryPrice: 0.42, exitPrice: 0.51, pnl: 90, entryTime: new Date(Date.now() - 691200000).toISOString(), exitTime: new Date(Date.now() - 604800000).toISOString(), exitReason: 'Take Profit' },
  { id: 9, strategy_id: 'vwap-reversion', strategy: 'VWAP Reversion', market: 'Tech Index', direction: 'long', entryPrice: 0.62, exitPrice: 0.58, pnl: -40, entryTime: new Date(Date.now() - 777600000).toISOString(), exitTime: new Date(Date.now() - 691200000).toISOString(), exitReason: 'Stop Loss' },
  { id: 10, strategy_id: 'mean-reversion-bands', strategy: 'Bollinger Bands', market: 'Oil Price', direction: 'long', entryPrice: 0.38, exitPrice: 0.45, pnl: 70, entryTime: new Date(Date.now() - 864000000).toISOString(), exitTime: new Date(Date.now() - 777600000).toISOString(), exitReason: 'Take Profit' }
];

// Export for global access
window.STRATEGIES_DATA = STRATEGIES_DATA;
window.COMPARISON_DATA = COMPARISON_DATA;
window.LATEST_RESULTS = LATEST_RESULTS;
window.RECOMMENDED_MARKETS = RECOMMENDED_MARKETS;
window.ACTIVE_MARKETS = ACTIVE_MARKETS;
window.EQUITY_DATA = EQUITY_DATA;
window.TRADES_DATA = TRADES_DATA;
window.OHLCV_DATA = OHLCV_DATA;
