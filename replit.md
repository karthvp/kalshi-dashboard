# Kalshi Trading Strategies Dashboard

## Overview
A static web dashboard for visualizing Kalshi trading strategies, backtest results, and market recommendations.

## Project Structure
```
kalshi-dashboard/
├── index.html              # Overview page
├── strategies.html         # Strategies page  
├── markets.html            # Markets page
├── backtests.html          # Backtests page
├── comparison.html         # Comparison page
├── login.html              # Login page
├── css/                    # Stylesheets
├── js/                     # JavaScript files
├── data/                   # Static JSON data files
├── scripts/                # Python scripts for data export
└── backtester/             # Python backtesting engine
```

## Technology Stack
- Frontend: Vanilla JS + Alpine.js (no build step)
- Charts: Lightweight Charts by TradingView
- CSS: Custom CSS with CSS variables for theming
- Data: Static JSON files
- Server: Python http.server

## Running the Project
The dashboard runs via Python's built-in HTTP server on port 5000.

## Authentication
The dashboard uses a simple client-side password check stored in localStorage.
