# Kalshi Trading Strategies Dashboard

A static web dashboard for visualizing Kalshi trading strategies, backtest results, and market recommendations.

## Features

- **Dark/Light Mode** - Toggle between themes with smooth transitions
- **Interactive Charts** - Candlestick charts with trade markers using Lightweight Charts
- **Strategy Comparison** - Compare 10 different trading strategies side by side
- **Market Recommendations** - View active markets with strategy match scores
- **Backtest Results** - Detailed trade analysis with equity curves
- **Responsive Design** - Works on desktop and mobile devices

## Pages

1. **Overview** (`index.html`) - KPI dashboard with equity curve and recent trades
2. **Strategies** (`strategies.html`) - All 10 strategies with parameters and performance
3. **Markets** (`markets.html`) - Active Kalshi markets filtered by time to expiration
4. **Backtests** (`backtests.html`) - Detailed backtest results with charts
5. **Comparison** (`comparison.html`) - Strategy rankings and comparisons

## Technology Stack

- **Frontend**: Vanilla JS + Alpine.js (no build step required)
- **Charts**: [Lightweight Charts](https://tradingview.github.io/lightweight-charts/) by TradingView
- **CSS**: Custom CSS with CSS variables for theming
- **Data**: Static JSON files

## Quick Start

1. Clone this repository
2. Open `index.html` in a browser (or use a local server)

```bash
# Option 1: Use Python's built-in server
cd kalshi-dashboard
python -m http.server 8000
# Open http://localhost:8000

# Option 2: Use Node's http-server
npx http-server -p 8000
```

## Updating Data

Run the Python export script to generate new JSON data:

```bash
python scripts/export_dashboard_data.py
```

This will update all files in the `data/` directory.

## Deployment

### GitHub Pages

1. Push this repository to GitHub
2. Go to Settings > Pages
3. Set source to "Deploy from a branch"
4. Select the `main` branch and `/ (root)` folder
5. Click Save

Your dashboard will be available at `https://<username>.github.io/kalshi-dashboard/`

### Replit Import

1. Go to [Replit](https://replit.com)
2. Click "Create Repl"
3. Choose "Import from GitHub"
4. Enter this repository's URL

## Project Structure

```
kalshi-dashboard/
├── index.html              # Overview page
├── strategies.html         # Strategies page
├── markets.html            # Markets page
├── backtests.html          # Backtests page
├── comparison.html         # Comparison page
├── css/
│   ├── styles.css          # Base styles, variables, theme
│   ├── animations.css      # Keyframes, transitions
│   └── components.css      # Cards, buttons, tables
├── js/
│   ├── app.js              # Alpine.js app + theme toggle
│   ├── charts.js           # Lightweight Charts rendering
│   ├── animations.js       # Count-up, stagger effects
│   └── data-loader.js      # JSON fetching utilities
├── data/
│   ├── meta.json           # Last updated, version
│   ├── strategies.json     # Strategy definitions
│   ├── markets/
│   │   ├── active.json     # Current markets
│   │   └── recommended.json
│   ├── results/
│   │   ├── latest.json     # Backtest summary
│   │   ├── trades.json     # Individual trades
│   │   ├── equity.json     # Equity curve
│   │   └── comparison.json # Strategy rankings
│   ├── sample/
│   │   └── ohlcv.json      # Sample chart data
│   └── recommendations/
│       └── iterations.json # Strategy improvements
└── scripts/
    └── export_dashboard_data.py
```

## Visual Design

- **Dark Mode** (default): Deep slate backgrounds (#0f172a → #1e293b)
- **Light Mode**: Clean white/gray backgrounds
- **Gradients**: Mesh gradients and linear gradients for visual appeal
- **Glass-morphism**: Cards with backdrop blur effects
- **Animations**: Staggered fade-ins, count-up numbers, hover effects

## Browser Support

- Chrome 80+
- Firefox 75+
- Safari 13+
- Edge 80+

## License

MIT License
