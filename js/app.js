/* ===========================================
   Kalshi Dashboard - Main App (Alpine.js)
   Uses embedded data from data.js
   =========================================== */

// Kalshi market URL helper
window.getKalshiUrl = function(market) {
  return market && market.webUrl ? market.webUrl : null;
};

// Initialize theme before Alpine loads
(function() {
  const savedTheme = localStorage.getItem('kalshi-theme');
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const theme = savedTheme || (prefersDark ? 'dark' : 'light');
  document.documentElement.setAttribute('data-theme', theme);
})();

// Main Alpine.js Application
document.addEventListener('alpine:init', () => {

  // Global Store for shared state
  Alpine.store('app', {
    theme: localStorage.getItem('kalshi-theme') || 'dark',
    mobileMenuOpen: false,
    loading: false,
    lastUpdated: null,

    toggleTheme() {
      this.theme = this.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', this.theme);
      localStorage.setItem('kalshi-theme', this.theme);

      // Trigger chart theme update if charts exist
      if (window.chartManager) {
        window.chartManager.updateTheme(this.theme);
      }
    },

    toggleMobileMenu() {
      this.mobileMenuOpen = !this.mobileMenuOpen;
    },

    closeMobileMenu() {
      this.mobileMenuOpen = false;
    },

    setLoading(state) {
      this.loading = state;
    },

    setLastUpdated(date) {
      this.lastUpdated = date;
    }
  });

  // Dashboard Overview Component
  Alpine.data('dashboard', () => ({
    kpis: {
      totalPnL: 0,
      targetPnL: 0,
      winRate: 0,
      targetWinRate: 0,
      activeStrategies: 0,
      targetActiveStrategies: 0,
      totalTrades: 0,
      wins: 0,
      losses: 0,
      bestStrategy: '-',
      bestStrategyWinRate: 0,
      bestStrategyPnL: 0
    },
    strategies: [],
    recentTrades: [],
    paperSummary: null,
    loaded: false,

    async init() {
      console.log('[Dashboard] Initializing with real data...');

      try {
        const [summaryRes, perfRes, tradesRes, paperRes] = await Promise.all([
          fetch('/api/dashboard/summary').then(r => r.json()).catch(() => null),
          fetch('/api/strategies/performance').then(r => r.json()).catch(() => null),
          fetch('/api/trades/recent?limit=10').then(r => r.json()).catch(() => null),
          fetch('/api/paper/summary').then(r => r.json()).catch(() => null)
        ]);

        // Dashboard summary
        if (summaryRes && summaryRes.success) {
          const s = summaryRes.summary;
          this.kpis.targetPnL = s.totalPnL || 0;
          this.kpis.targetWinRate = s.winRate || 0;
          this.kpis.targetActiveStrategies = s.activeStrategies || 0;
          this.kpis.totalTrades = s.totalTrades || 0;
          this.kpis.bestStrategy = s.bestStrategy || '-';
          Alpine.store('app').setLastUpdated(s.lastUpdated || new Date().toISOString());
        }

        // Strategy performance
        if (perfRes && perfRes.success) {
          this.strategies = perfRes.strategies || [];
          // Find best strategy details
          if (this.strategies.length > 0) {
            const best = this.strategies[0]; // sorted by P&L
            this.kpis.bestStrategyWinRate = best.winRate || 0;
            this.kpis.bestStrategyPnL = best.totalPnL || 0;
          }
          // Sum wins/losses from strategies
          this.kpis.wins = this.strategies.reduce((sum, s) => sum + (s.wins || 0), 0);
          this.kpis.losses = this.strategies.reduce((sum, s) => sum + (s.losses || 0), 0);
        }

        // Recent trades
        if (tradesRes && tradesRes.success) {
          this.recentTrades = tradesRes.trades || [];
        }

        // Paper portfolio
        if (paperRes && paperRes.success) {
          this.paperSummary = paperRes.summary;
        }

      } catch (e) {
        console.error('[Dashboard] Error fetching data:', e);
      }

      this.$nextTick(() => {
        this.animateCounters();
        this.initStrategyChart();
        this.loaded = true;
      });
    },

    initStrategyChart() {
      const canvas = document.getElementById('strategy-perf-chart');
      if (!canvas || !this.strategies.length || typeof Chart === 'undefined') return;
      const labels = this.strategies.map(s => s.name || s.id);
      const pnlData = this.strategies.map(s => s.totalPnL || 0);
      const colors = pnlData.map(v => v >= 0 ? 'rgba(16, 185, 129, 0.7)' : 'rgba(244, 63, 94, 0.7)');
      const borderColors = pnlData.map(v => v >= 0 ? '#10b981' : '#f43f5e');
      new Chart(canvas, {
        type: 'bar',
        data: {
          labels,
          datasets: [{
            label: 'Total P&L ($)',
            data: pnlData,
            backgroundColor: colors,
            borderColor: borderColors,
            borderWidth: 1,
            borderRadius: 4
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: '#9ca3af', font: { size: 10 } }, grid: { display: false } },
            y: { ticks: { color: '#9ca3af', callback: v => '$' + v }, grid: { color: 'rgba(16,185,129,0.1)' } }
          }
        }
      });
    },

    animateCounters() {
      animateValue(val => this.kpis.totalPnL = val, 0, this.kpis.targetPnL, 1500, 2);
      animateValue(val => this.kpis.winRate = val, 0, this.kpis.targetWinRate, 1500, 1);
      animateValue(val => this.kpis.activeStrategies = Math.round(val), 0, this.kpis.targetActiveStrategies, 1000, 0);
    },

    formatCurrency(value) {
      const prefix = value >= 0 ? '+$' : '-$';
      return prefix + Math.abs(value).toLocaleString('en-US', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      });
    },

    formatPercent(value) {
      return value.toFixed(1) + '%';
    },

    getPnLClass(value) {
      return value >= 0 ? 'success' : 'danger';
    }
  }));

  // Strategies Page Component
  Alpine.data('strategies', () => ({
    strategies: [],
    communityStrategies: [],
    showSubmitModal: false,
    submitInput: '',
    submitLoading: false,
    submitError: null,
    submitSuccess: null,
    filter: 'all',
    expandedId: null,
    loaded: false,
    error: null,

    async init() {
      console.log('[Strategies] Initializing with real data...');

      // Build static descriptions lookup
      const staticData = {};
      (window.STRATEGIES_DATA || []).forEach(s => { staticData[s.id] = s; });

      try {
        const res = await fetch('/api/strategies/performance');
        const data = await res.json();

        if (data.success && data.strategies && data.strategies.length > 0) {
          // Merge real performance with static descriptions
          this.strategies = data.strategies.map(s => ({
            ...s,
            description: (staticData[s.id] || {}).description || '',
            preferredCategories: (staticData[s.id] || {}).preferredCategories || [],
            optimalTimeframes: (staticData[s.id] || {}).optimalTimeframes || []
          }));
        } else {
          // Fallback to static config with zero performance
          this.strategies = (window.STRATEGIES_DATA || []).map(s => ({
            ...s,
            totalPnL: 0, wins: 0, losses: 0, avgPnL: 0, totalTrades: 0,
            bestTrade: null, worstTrade: null, winRate: 0
          }));
          if (this.strategies.length === 0) {
            this.error = 'No strategy data available';
          }
        }
      } catch (e) {
        console.error('[Strategies] Error fetching performance:', e);
        this.strategies = (window.STRATEGIES_DATA || []).map(s => ({
          ...s, totalPnL: 0, wins: 0, losses: 0, avgPnL: 0, totalTrades: 0,
          bestTrade: null, worstTrade: null, winRate: 0
        }));
        this.error = 'Could not load live performance data';
      }

      this.loaded = true;
      console.log('[Strategies] Loaded', this.strategies.length, 'strategies');

      // Fetch community strategies
      try {
        const communityRes = await fetch('/api/strategies/community');
        const communityData = await communityRes.json();
        if (communityData.success && communityData.strategies) {
          this.communityStrategies = communityData.strategies;
          console.log('[Strategies] Loaded', this.communityStrategies.length, 'community strategies');
        }
      } catch (e) {
        // Community strategies are optional
        console.log('[Strategies] Community strategies not available');
      }
    },

    get allStrategiesMerged() {
      return [...this.strategies, ...this.communityStrategies];
    },

    get filteredStrategies() {
      const all = this.allStrategiesMerged;
      if (this.filter === 'all') return all;
      return all.filter(s => s.type === this.filter);
    },

    get strategyTypes() {
      const types = [...new Set(this.allStrategiesMerged.map(s => s.type))];
      return ['all', ...types];
    },

    setFilter(type) {
      this.filter = type;
    },

    toggleExpand(id) {
      this.expandedId = this.expandedId === id ? null : id;
    },

    isExpanded(id) {
      return this.expandedId === id;
    },

    getTypeColor(type) {
      const colors = {
        'momentum': 'emerald',
        'volume': 'sky',
        'mean-reversion': 'amber',
        'trend': 'purple',
        'breakout': 'rose',
        'scalping': 'primary',
        'arbitrage': 'violet'
      };
      return colors[type] || 'primary';
    },

    optimizingId: null,
    optimizeResult: null,

    async optimizeStrategy(strategyId) {
      this.optimizingId = strategyId;
      this.optimizeResult = null;
      try {
        const res = await fetch(`/api/strategies/${strategyId}/optimize`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ strategy_id: strategyId })
        });
        const data = await res.json();
        if (data.success) {
          this.optimizeResult = data.optimization;
        }
      } catch (e) {
        console.error('[Strategies] Optimize error:', e);
      } finally {
        this.optimizingId = null;
      }
    },

    async loadOptimizedParams(strategyId) {
      try {
        const res = await fetch(`/api/strategies/${strategyId}/optimized-params`);
        const data = await res.json();
        return data.optimized || null;
      } catch (e) {
        return null;
      }
    },

    openSubmitModal() {
      this.showSubmitModal = true;
      this.submitInput = '';
      this.submitError = null;
      this.submitSuccess = null;
    },

    closeSubmitModal() {
      this.showSubmitModal = false;
      this.submitInput = '';
      this.submitError = null;
      this.submitSuccess = null;
    },

    async submitStrategy() {
      if (!this.submitInput.trim() || this.submitLoading) return;
      this.submitLoading = true;
      this.submitError = null;
      this.submitSuccess = null;

      try {
        const token = typeof getAuthToken === 'function' ? getAuthToken() : '';
        const res = await fetch('/api/strategies/community/submit', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + token
          },
          body: JSON.stringify({ input: this.submitInput })
        });
        const data = await res.json();

        if (data.success && data.strategy) {
          this.communityStrategies.unshift(data.strategy);
          this.submitSuccess = `Strategy "${data.strategy.name}" submitted successfully!`;
          setTimeout(() => this.closeSubmitModal(), 2000);
        } else {
          this.submitError = data.error || 'Failed to submit strategy';
        }
      } catch (e) {
        this.submitError = 'Network error. Please try again.';
        console.error('[Strategies] Submit error:', e);
      } finally {
        this.submitLoading = false;
      }
    }
  }));

  // Markets Page Component
  Alpine.data('markets', () => ({
    activeMarkets: [],
    recommendedMarkets: [],
    activeTab: '24h',
    typeFilter: 'all',
    sortBy: 'volume',
    sortDir: 'desc',
    loaded: false,

    init() {
      console.log('[Markets] Initializing with embedded data...');

      // Use embedded data directly
      this.activeMarkets = window.ACTIVE_MARKETS || [];
      this.recommendedMarkets = window.RECOMMENDED_MARKETS || [];
      this.loaded = true;

      console.log('[Markets] Loaded', this.activeMarkets.length, 'active markets');
    },

    get filteredMarkets() {
      let markets = this.activeMarkets.filter(m => {
        // Time filter
        const hoursToExpiry = (new Date(m.expiresAt) - new Date()) / (1000 * 60 * 60);
        let passesTimeFilter;
        switch (this.activeTab) {
          case '24h': passesTimeFilter = hoursToExpiry <= 24; break;
          case '7d': passesTimeFilter = hoursToExpiry <= 168; break;
          case '30d': passesTimeFilter = hoursToExpiry <= 720; break;
          default: passesTimeFilter = true;
        }

        // Market type filter
        const passesTypeFilter = this.typeFilter === 'all' ||
          m.marketType === this.typeFilter;

        return passesTimeFilter && passesTypeFilter;
      });

      // Sort
      markets.sort((a, b) => {
        let aVal = a[this.sortBy];
        let bVal = b[this.sortBy];
        if (this.sortDir === 'desc') [aVal, bVal] = [bVal, aVal];
        return aVal > bVal ? 1 : -1;
      });

      return markets;
    },

    setTab(tab) {
      this.activeTab = tab;
    },

    toggleSort(field) {
      if (this.sortBy === field) {
        this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
      } else {
        this.sortBy = field;
        this.sortDir = 'desc';
      }
    },

    formatExpiry(dateStr) {
      const date = new Date(dateStr);
      const now = new Date();
      const hours = Math.floor((date - now) / (1000 * 60 * 60));

      if (hours < 24) return `${hours}h`;
      const days = Math.floor(hours / 24);
      return `${days}d`;
    },

    getExpiryUrgency(dateStr) {
      const hours = (new Date(dateStr) - new Date()) / (1000 * 60 * 60);
      if (hours < 12) return 'danger';
      if (hours < 48) return 'warning';
      return 'info';
    }
  }));

  // Backtests Page Component
  Alpine.data('backtests', () => ({
    metrics: {
      totalReturn: 0,
      winRate: 0,
      totalTrades: 0,
      profitFactor: 0,
      sharpeRatio: 0,
      maxDrawdown: 0,
      avgWin: 0,
      avgLoss: 0,
      largestWin: 0,
      largestLoss: 0,
      avgHoldingPeriod: '-'
    },
    trades: [],
    equityData: [],
    strategies: [],
    selectedStrategy: null,
    selectedTradeId: null,
    exitReasons: [],
    loaded: false,
    backtestTicker: '',
    backtestRunning: false,

    async init() {
      console.log('[Backtests] Initializing with real data...');

      // Fetch real trades and strategy performance
      try {
        const [perfRes, tradesRes] = await Promise.all([
          fetch('/api/strategies/performance').then(r => r.json()).catch(() => null),
          fetch('/api/trades/recent?limit=100').then(r => r.json()).catch(() => null)
        ]);

        if (perfRes && perfRes.success && perfRes.strategies.length > 0) {
          this.strategies = perfRes.strategies;
        } else {
          this.strategies = window.STRATEGIES_DATA || [];
        }

        if (tradesRes && tradesRes.success && tradesRes.trades.length > 0) {
          // Map API trades to expected format
          this.trades = tradesRes.trades.map((t, i) => ({
            id: i + 1,
            strategy_id: t.strategy_id,
            strategy: (t.strategy_id || '').split('-').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' '),
            market: t.market_title || t.ticker,
            direction: t.signal_type === 'BUY' ? 'long' : 'short',
            entryPrice: t.entry_price,
            exitPrice: t.current_price,
            pnl: t.pnl || 0,
            entryTime: t.time,
            exitTime: null,
            exitReason: t.pnl > 0 ? 'Take Profit' : 'Stop Loss'
          }));
        } else {
          this.trades = window.TRADES_DATA || [];
        }
      } catch (e) {
        console.error('[Backtests] Error fetching data:', e);
        this.trades = window.TRADES_DATA || [];
        this.strategies = window.STRATEGIES_DATA || [];
      }

      this.equityData = window.EQUITY_DATA || {};
      this.loaded = true;

      // Set default selected strategy (check URL param first)
      const urlParams = new URLSearchParams(window.location.search);
      const strategyParam = urlParams.get('strategy');

      if (strategyParam && this.strategies.find(s => s.id === strategyParam)) {
        this.selectedStrategy = strategyParam;
      } else if (this.strategies.length > 0) {
        this.selectedStrategy = this.strategies[0].id;
      }

      // Update metrics for selected strategy
      this.updateMetrics();
      this.exitReasons = this.calculateExitReasons();

      // Initialize charts after DOM is ready
      this.$nextTick(() => {
        this.initCharts();
      });

      console.log('[Backtests] Loaded', this.trades.length, 'trades');
    },

    initCharts() {
      // Check if LightweightCharts library loaded
      if (typeof LightweightCharts === 'undefined') {
        console.warn('[Backtests] LightweightCharts not available - showing placeholders');
        this.showChartPlaceholder('candlestick-chart', 'Charts unavailable - external library failed to load');
        this.showChartPlaceholder('equity-chart', 'Charts unavailable - external library failed to load');
        return;
      }

      if (!window.chartManager) {
        console.warn('[Backtests] ChartManager not available');
        return;
      }

      // Get OHLCV data
      const ohlcvData = window.OHLCV_DATA || [];

      // Get equity data for selected strategy
      const strategyEquity = this.equityData.byStrategy?.[this.selectedStrategy];
      const equityData = strategyEquity?.data || [];

      // Get trades for markers
      const trades = this.filteredTrades;

      console.log('[Backtests] Initializing charts with', ohlcvData.length, 'candles,', equityData.length, 'equity points');

      // Initialize candlestick chart with trade markers
      if (ohlcvData.length > 0) {
        window.chartManager.createCandlestickChart('candlestick-chart', ohlcvData, trades);
      }

      // Initialize equity curve
      if (equityData.length > 0) {
        window.chartManager.createEquityChart('equity-chart', equityData);
      }
    },

    showChartPlaceholder(containerId, message) {
      const container = document.getElementById(containerId);
      if (container) {
        container.innerHTML = `
          <div style="display: flex; align-items: center; justify-content: center; height: 100%; color: var(--text-muted); font-size: 14px; text-align: center; padding: 2rem;">
            <div>
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin: 0 auto 1rem; opacity: 0.5;">
                <path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>
              </svg>
              <p>${message}</p>
              <p style="margin-top: 0.5rem; font-size: 12px;">Try refreshing the page</p>
            </div>
          </div>
        `;
      }
    },

    updateMetrics() {
      const strategy = this.selectedStrategyData;
      const trades = this.filteredTrades;

      // Strategy-level metrics (use real API fields with fallback to old fields)
      this.metrics.totalReturn = strategy.totalPnL || strategy.totalReturn || 0;
      this.metrics.winRate = strategy.winRate || 0;
      this.metrics.totalTrades = strategy.totalTrades || 0;
      this.metrics.profitFactor = strategy.profitFactor || 0;
      this.metrics.sharpeRatio = strategy.sharpeRatio || 0;
      this.metrics.maxDrawdown = strategy.maxDrawdown || 0;

      // Trade-level stats
      const tradeStats = this.calculateTradeStats(trades);
      this.metrics.avgWin = tradeStats.avgWin;
      this.metrics.avgLoss = tradeStats.avgLoss;
      this.metrics.largestWin = strategy.bestTrade || tradeStats.largestWin;
      this.metrics.largestLoss = strategy.worstTrade || tradeStats.largestLoss;
      this.metrics.avgHoldingPeriod = tradeStats.avgHoldingPeriod;
    },

    calculateTradeStats(trades) {
      if (!trades || trades.length === 0) {
        return { avgWin: 0, avgLoss: 0, largestWin: 0, largestLoss: 0, avgHoldingPeriod: '-' };
      }

      const wins = trades.filter(t => t.pnl > 0);
      const losses = trades.filter(t => t.pnl < 0);

      const avgWin = wins.length > 0 ? wins.reduce((sum, t) => sum + t.pnl, 0) / wins.length : 0;
      const avgLoss = losses.length > 0 ? losses.reduce((sum, t) => sum + t.pnl, 0) / losses.length : 0;
      const largestWin = wins.length > 0 ? Math.max(...wins.map(t => t.pnl)) : 0;
      const largestLoss = losses.length > 0 ? Math.min(...losses.map(t => t.pnl)) : 0;

      // Calculate average holding period
      let totalHoldingMs = 0;
      let validTrades = 0;
      trades.forEach(t => {
        if (t.entryTime && t.exitTime) {
          const holdingMs = new Date(t.exitTime) - new Date(t.entryTime);
          if (holdingMs > 0) {
            totalHoldingMs += holdingMs;
            validTrades++;
          }
        }
      });

      let avgHoldingPeriod = '-';
      if (validTrades > 0) {
        const avgMs = totalHoldingMs / validTrades;
        const hours = Math.floor(avgMs / (1000 * 60 * 60));
        if (hours < 24) {
          avgHoldingPeriod = `${hours}h`;
        } else {
          const days = Math.floor(hours / 24);
          avgHoldingPeriod = `${days}d ${hours % 24}h`;
        }
      }

      return { avgWin, avgLoss, largestWin, largestLoss, avgHoldingPeriod };
    },

    calculateExitReasons() {
      const trades = this.filteredTrades;
      const reasons = {};
      trades.forEach(t => {
        const reason = t.exitReason || 'Unknown';
        reasons[reason] = (reasons[reason] || 0) + 1;
      });

      return Object.entries(reasons).map(([reason, count]) => ({
        reason,
        count,
        percentage: trades.length > 0 ? (count / trades.length * 100).toFixed(1) : 0
      }));
    },

    get filteredTrades() {
      if (!this.selectedStrategy) return this.trades;
      return this.trades.filter(t => t.strategy_id === this.selectedStrategy);
    },

    get selectedStrategyData() {
      return this.strategies.find(s => s.id === this.selectedStrategy) || {};
    },

    selectStrategy(id) {
      this.selectedStrategy = id;
      this.updateMetrics();
      this.exitReasons = this.calculateExitReasons();
      // Reinitialize charts with new strategy data
      this.$nextTick(() => {
        this.initCharts();
      });
    },

    selectTrade(id) {
      this.selectedTradeId = this.selectedTradeId === id ? null : id;
    },

    isSelected(id) {
      return this.selectedTradeId === id;
    },

    formatDate(dateStr) {
      return new Date(dateStr).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    },

    async runBacktest() {
      if (!this.selectedStrategy || !this.backtestTicker.trim()) return;
      this.backtestRunning = true;
      try {
        const res = await fetch('/api/backtests/run', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            strategy_id: this.selectedStrategy,
            market_id: this.backtestTicker.trim()
          })
        });
        const data = await res.json();
        if (data.success && data.result) {
          this.metrics = {
            totalReturn: data.result.total_return || 0,
            winRate: data.result.win_rate || 0,
            totalTrades: data.result.total_trades || 0,
            profitFactor: data.result.profit_factor || 0,
            sharpeRatio: data.result.sharpe_ratio || 0,
            maxDrawdown: data.result.max_drawdown || 0,
            avgWin: 0, avgLoss: 0, largestWin: 0, largestLoss: 0,
            avgHoldingPeriod: '-'
          };
          if (data.result.trades) {
            this.trades = data.result.trades.map((t, i) => ({
              id: i + 1, strategy_id: this.selectedStrategy,
              strategy: this.selectedStrategyData.name || this.selectedStrategy,
              market: this.backtestTicker.trim(),
              direction: t.direction || 'long',
              entryPrice: t.entry_price, exitPrice: t.exit_price,
              pnl: t.pnl || 0, entryTime: t.entry_time,
              exitTime: t.exit_time, exitReason: t.exit_reason || 'Unknown'
            }));
          }
          this.exitReasons = this.calculateExitReasons();
          this.$nextTick(() => this.initCharts());
        }
      } catch (e) {
        console.error('[Backtests] Run backtest error:', e);
      } finally {
        this.backtestRunning = false;
      }
    }
  }));

  // Comparison Page Component
  Alpine.data('comparison', () => ({
    comparison: [],
    insights: [],
    sortBy: 'totalPnL',
    sortDir: 'desc',
    loaded: false,

    async init() {
      console.log('[Comparison] Initializing with real data...');

      try {
        const res = await fetch('/api/strategies/performance');
        const data = await res.json();

        if (data.success && data.strategies && data.strategies.length > 0) {
          this.comparison = data.strategies;
          // Generate real insights
          const sorted = [...data.strategies].sort((a, b) => b.totalPnL - a.totalPnL);
          const bestReturn = sorted[0];
          const bestWR = [...data.strategies].sort((a, b) => b.winRate - a.winRate)[0];
          this.insights = [];
          if (bestReturn) this.insights.push(`Highest P&L: ${bestReturn.name} ($${bestReturn.totalPnL.toFixed(2)})`);
          if (bestWR) this.insights.push(`Best Win Rate: ${bestWR.name} (${bestWR.winRate}%)`);
        } else {
          // Fallback
          const fallback = window.COMPARISON_DATA || { strategies: [], insights: [] };
          this.comparison = fallback.strategies || [];
          this.insights = fallback.insights || [];
        }
      } catch (e) {
        console.error('[Comparison] Error fetching data:', e);
        const fallback = window.COMPARISON_DATA || { strategies: [], insights: [] };
        this.comparison = fallback.strategies || [];
        this.insights = fallback.insights || [];
      }

      this.loaded = true;
      console.log('[Comparison] Loaded', this.comparison.length, 'strategies');
    },

    get sortedStrategies() {
      return [...this.comparison].sort((a, b) => {
        let aVal = a[this.sortBy];
        let bVal = b[this.sortBy];
        if (this.sortDir === 'desc') [aVal, bVal] = [bVal, aVal];
        return aVal > bVal ? 1 : -1;
      });
    },

    get topThree() {
      return this.sortedStrategies.slice(0, 3);
    },

    toggleSort(field) {
      if (this.sortBy === field) {
        this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
      } else {
        this.sortBy = field;
        this.sortDir = 'desc';
      }
    },

    getBarWidth(value, max) {
      if (max === 0) return 0;
      return Math.abs(value) / Math.abs(max) * 100;
    },

    getMedalColor(index) {
      const colors = ['#fbbf24', '#94a3b8', '#cd7f32'];
      return colors[index] || '#6366f1';
    },

    getReturnClass(value) {
      return value >= 0 ? 'text-emerald-500' : 'text-rose-500';
    }
  }));

  // Outcomes Page Component
  Alpine.data('outcomes', () => ({
    outcomes: [],
    summary: {},
    sortBy: 'time',
    sortDir: 'desc',
    searchQuery: '',
    filterType: 'All',
    filterStatus: 'All',
    loading: true,
    error: null,
    loaded: false,

    async init() {
      console.log('[Outcomes] Initializing...');
      await this.loadOutcomes();
    },

    async loadOutcomes() {
      this.loading = true;
      this.error = null;

      try {
        const res = await fetch('/api/outcomes');
        const data = await res.json();

        if (data.success) {
          this.outcomes = data.outcomes || [];
          this.summary = data.summary || {};
          if (data.message) {
            console.log('[Outcomes]', data.message);
          }
        } else {
          this.error = data.error || 'Failed to load outcomes';
        }
      } catch (e) {
        this.error = 'Failed to connect to API server. Make sure the Flask server is running.';
        console.error('[Outcomes] Error:', e);
      } finally {
        this.loading = false;
        this.loaded = true;
      }

      console.log('[Outcomes] Loaded', this.outcomes.length, 'outcomes');
    },

    get filteredOutcomes() {
      let results = this.outcomes;

      // Search filter
      if (this.searchQuery) {
        const q = this.searchQuery.toLowerCase();
        results = results.filter(o =>
          (o.market_title || '').toLowerCase().includes(q) ||
          (o.ticker || '').toLowerCase().includes(q) ||
          (o.strategy_id || '').toLowerCase().includes(q) ||
          (o.reason || '').toLowerCase().includes(q)
        );
      }

      // Signal type filter
      if (this.filterType !== 'All') {
        results = results.filter(o => o.signal_type === this.filterType);
      }

      // Status filter
      if (this.filterStatus !== 'All') {
        if (this.filterStatus === 'Settled') {
          results = results.filter(o => o.status === 'settled');
        } else if (this.filterStatus === 'Active') {
          results = results.filter(o => o.status === 'active' || o.status === 'expired');
        }
      }

      // Sort
      results = [...results].sort((a, b) => {
        let aVal = a[this.sortBy];
        let bVal = b[this.sortBy];

        // Push nulls to bottom
        if (aVal == null && bVal == null) return 0;
        if (aVal == null) return 1;
        if (bVal == null) return -1;

        if (this.sortDir === 'desc') [aVal, bVal] = [bVal, aVal];
        return aVal > bVal ? 1 : aVal < bVal ? -1 : 0;
      });

      return results;
    },

    toggleSort(field) {
      if (this.sortBy === field) {
        this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
      } else {
        this.sortBy = field;
        this.sortDir = field === 'time' ? 'desc' : 'desc';
      }
    },

    setFilterType(type) {
      this.filterType = type;
    },

    setFilterStatus(status) {
      this.filterStatus = status;
    },

    formatDate(dateStr) {
      if (!dateStr) return '-';
      return new Date(dateStr).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    },

    formatPrice(price) {
      if (price === null || price === undefined) return '-';
      return (price * 100).toFixed(0) + '\u00A2';
    },

    formatPnL(pnl) {
      if (pnl === null || pnl === undefined) return '-';
      const prefix = pnl >= 0 ? '+$' : '-$';
      return prefix + Math.abs(pnl).toFixed(2);
    },

    formatTotalPnL(pnl) {
      if (!pnl && pnl !== 0) return '$0.00';
      const prefix = pnl >= 0 ? '+$' : '-$';
      return prefix + Math.abs(pnl).toFixed(2);
    },

    formatStrategy(id) {
      if (!id) return '-';
      return id.split('-').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
    },

    formatConfidence(conf) {
      if (conf === null || conf === undefined) return '-';
      return (conf * 100).toFixed(0) + '%';
    },

    getPnLClass(pnl) {
      if (pnl === null || pnl === undefined) return '';
      return pnl >= 0 ? 'text-success' : 'text-danger';
    },

    getSignalClass(type) {
      if (type === 'BUY') return 'badge-success';
      if (type === 'SELL') return 'badge-danger';
      return 'badge-secondary';
    },

    getStatusClass(status) {
      if (status === 'settled') return 'badge-primary';
      if (status === 'active') return 'badge-warning';
      if (status === 'expired') return 'badge-secondary';
      return 'badge-secondary';
    },

    getStatusLabel(status) {
      if (status === 'settled') return 'Settled';
      if (status === 'active') return 'Active';
      if (status === 'expired') return 'Expired';
      return 'Unknown';
    }
  }));

  // Live Strategy Testing Component
  Alpine.data('live', () => ({
    markets: [],
    strategies: [],
    selectedMarket: null,
    selectedStrategy: null,
    selectedCategory: 'all',
    marketData: null,
    signals: [],
    position: null,
    metrics: {},
    loading: false,
    error: null,
    autoRefresh: true,
    refreshInterval: null,
    lastRefresh: null,
    isConnected: false,
    chart: null,
    usingDemoData: false,
    noDataForMarket: false,
    signalsLoading: false,
    consensusData: null,
    newsHeadlines: [],

    get categories() {
      const cats = [...new Set(this.markets.map(m => m.category).filter(Boolean))];
      return ['all', ...cats.sort()];
    },

    get filteredMarkets() {
      if (this.selectedCategory === 'all') return this.markets;
      return this.markets.filter(m => m.category === this.selectedCategory);
    },

    setCategory(cat) {
      this.selectedCategory = cat;
      // Reset selected market if it's no longer in filtered list
      if (this.selectedMarket) {
        const stillValid = this.filteredMarkets.some(m =>
          (m.ticker || m.id) === this.selectedMarket
        );
        if (!stillValid && this.filteredMarkets.length > 0) {
          this.selectedMarket = this.filteredMarkets[0].ticker || this.filteredMarkets[0].id;
          this.loadMarketData();
        }
      }
    },

    async init() {
      console.log('[Live] Initializing...');

      // Load strategies from embedded data
      this.strategies = window.STRATEGIES_DATA || [];

      // Set default strategy
      if (this.strategies.length > 0) {
        this.selectedStrategy = this.strategies[0].id;
      }

      // Check API health and load markets
      await this.checkConnection();
      await this.loadMarkets();

      // Load signals if both market and strategy are selected after init
      if (this.selectedMarket && this.selectedStrategy) {
        await this.loadSignals();
      }

      // Start auto-refresh
      if (this.autoRefresh) {
        this.startAutoRefresh();
      }

      console.log('[Live] Initialized with', this.markets.length, 'markets');
    },

    async checkConnection() {
      try {
        const res = await fetch('/api/health');
        const data = await res.json();
        this.isConnected = data.status === 'ok' && data.api_connected;
        console.log('[Live] API connection:', this.isConnected ? 'connected' : 'disconnected');
      } catch (e) {
        this.isConnected = false;
        console.warn('[Live] API health check failed:', e.message);
      }
    },

    async loadMarkets() {
      try {
        this.loading = true;
        this.error = null;
        const res = await fetch('/api/markets');
        const data = await res.json();

        if (data.success) {
          this.markets = data.markets || [];
          this.usingDemoData = data.isDemo || false;

          // Check if all markets have no price data (fallback scenario)
          const hasActiveMarket = this.markets.some(m =>
            (m.yesPrice && m.yesPrice > 0) || (m.volume && m.volume > 0)
          );

          if (!hasActiveMarket && window.ACTIVE_MARKETS && window.ACTIVE_MARKETS.length > 0) {
            console.log('[Live] No active markets from API, using embedded demo data');
            this.markets = window.ACTIVE_MARKETS.map(m => ({
              ...m,
              ticker: m.id,
              isDemo: true
            }));
            this.usingDemoData = true;
          }

          // Auto-select first market if none selected
          if (!this.selectedMarket && this.markets.length > 0) {
            this.selectedMarket = this.markets[0].ticker || this.markets[0].id;
            await this.loadMarketData();
          }

          if (this.usingDemoData) {
            console.log('[Live] Using demo data - no active markets available from Kalshi API');
          }
        } else {
          this.error = data.error || 'Failed to load markets';
        }
      } catch (e) {
        // Fallback to embedded data on network error
        if (window.ACTIVE_MARKETS && window.ACTIVE_MARKETS.length > 0) {
          console.log('[Live] API unavailable, using embedded demo data');
          this.markets = window.ACTIVE_MARKETS.map(m => ({
            ...m,
            ticker: m.id,
            isDemo: true
          }));
          this.usingDemoData = true;
          if (this.markets.length > 0) {
            this.selectedMarket = this.markets[0].ticker;
          }
        } else {
          this.error = 'Failed to connect to API server. Make sure the Flask server is running.';
        }
        console.error('[Live] Error loading markets:', e);
      } finally {
        this.loading = false;
      }
    },

    async loadMarketData() {
      if (!this.selectedMarket) return;

      this.noDataForMarket = false;

      try {
        const res = await fetch(`/api/market/${this.selectedMarket}`);
        const data = await res.json();

        if (data.success) {
          this.marketData = data.market;

          // Check if we got history data
          const history = data.history || [];
          if (history.length === 0) {
            this.noDataForMarket = true;
            console.warn('[Live] No price history for market:', this.selectedMarket);
          }

          this.updateChart(history);

          // Load signals if strategy is selected and we have data
          if (this.selectedStrategy && history.length > 0) {
            await this.loadSignals();
          } else if (history.length === 0) {
            // Clear signals when no data
            this.signals = [];
            this.position = null;
            this.metrics = { message: 'No price history available for this market' };
          }
        } else {
          this.noDataForMarket = true;
          console.error('[Live] Failed to load market data:', data.error);
        }
      } catch (e) {
        this.noDataForMarket = true;
        console.error('[Live] Error loading market data:', e);
      }

      this.lastRefresh = new Date();
    },

    async loadSignals() {
      if (!this.selectedMarket || !this.selectedStrategy) return;

      this.signalsLoading = true;
      try {
        // Check if consensus mode
        if (this.selectedStrategy === 'consensus') {
          const res = await fetch(`/api/signals/consensus/${this.selectedMarket}`);
          const data = await res.json();
          if (data.success && data.consensus) {
            this.consensusData = data.consensus;
            this.signals = (data.consensus.individual_signals || []).map((s, i) => ({
              index: i, time: '', type: s.signal, price: s.price,
              reason: `${s.strategy_id} (weight: ${s.weight})`
            }));
            this.position = data.consensus.direction === 'BUY' ? { side: 'long' } : null;
            this.metrics = {
              totalSignals: this.signals.length,
              buySignals: this.signals.filter(s => s.type === 'BUY').length,
              sellSignals: this.signals.filter(s => s.type === 'SELL').length,
              consensusScore: data.consensus.consensus_score,
              direction: data.consensus.direction
            };
          }
        } else {
          const res = await fetch(`/api/signals/${this.selectedMarket}/${this.selectedStrategy}`);
          const data = await res.json();
          if (data.success) {
            this.signals = data.signals || [];
            this.position = data.position;
            this.metrics = data.metrics || {};
            this.updateChartMarkers();
          }
          this.consensusData = null;
        }

        // Load news for context
        const category = this.marketData?.category || 'all';
        try {
          const newsRes = await fetch(`/api/news?category=${category}&limit=5`);
          const newsData = await newsRes.json();
          if (newsData.success) {
            this.newsHeadlines = newsData.headlines || [];
          }
        } catch (e) { /* news is optional */ }
      } catch (e) {
        console.error('[Live] Error loading signals:', e);
      } finally {
        this.signalsLoading = false;
      }
    },

    updateChart(history) {
      if (!window.chartManager) return;

      const containerId = 'live-chart';
      const container = document.getElementById(containerId);
      if (!container) return;

      // Transform history to OHLCV format if needed
      const ohlcv = history || [];

      if (ohlcv.length > 0) {
        // Create or update chart
        window.chartManager.createLiveChart(containerId, ohlcv, this.signals);
      }
    },

    updateChartMarkers() {
      if (!window.chartManager) return;
      // ChartManager will handle marker updates
      window.chartManager.updateLiveMarkers(this.signals);
    },

    async refresh() {
      await this.loadMarketData();
    },

    async onMarketChange() {
      this.signals = [];
      this.position = null;
      this.metrics = {};
      await this.loadMarketData();
    },

    async onStrategyChange() {
      if (this.selectedMarket) {
        await this.loadSignals();
      }
    },

    startAutoRefresh() {
      if (this.refreshInterval) {
        clearInterval(this.refreshInterval);
      }
      this.refreshInterval = setInterval(() => {
        if (this.autoRefresh && this.selectedMarket) {
          this.refresh();
        }
      }, 30000); // Refresh every 30 seconds
    },

    toggleAutoRefresh() {
      this.autoRefresh = !this.autoRefresh;
      if (this.autoRefresh) {
        this.startAutoRefresh();
      } else if (this.refreshInterval) {
        clearInterval(this.refreshInterval);
        this.refreshInterval = null;
      }
    },

    formatPrice(price) {
      if (price === null || price === undefined) return '-';
      return (price * 100).toFixed(0) + '¢';
    },

    formatTime(dateStr) {
      if (!dateStr) return '-';
      return new Date(dateStr).toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit'
      });
    },

    formatDate(dateStr) {
      if (!dateStr) return '-';
      return new Date(dateStr).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    },

    getSignalClass(type) {
      if (type === 'BUY' || type === 'LONG') return 'badge-success';
      if (type === 'SELL' || type === 'SHORT') return 'badge-danger';
      return 'badge-secondary';
    },

    get selectedStrategyData() {
      return this.strategies.find(s => s.id === this.selectedStrategy) || {};
    },

    get currentSignal() {
      if (this.signals.length > 0) {
        const lastSignal = this.signals[this.signals.length - 1];
        if (lastSignal.type === 'BUY') return 'LONG';
        if (lastSignal.type === 'SELL') return 'FLAT';
      }
      return this.metrics.currentSignal || 'HOLD';
    },

    getCurrentSignal() {
      return this.currentSignal;
    },

    getPositionStatus() {
      if (!this.position) return 'FLAT';
      return this.position.side?.toUpperCase() || 'FLAT';
    },

    getUnrealizedPnL() {
      return this.metrics.unrealizedPnL || 0;
    },

    destroy() {
      if (this.refreshInterval) {
        clearInterval(this.refreshInterval);
      }
    }
  }));

  // Explore Markets Page Component
  Alpine.data('explore', () => ({
    metric: 'openInterest',      // 'openInterest' or 'volume'
    timeframe: '2w',
    breadcrumbs: [],
    currentView: null,
    rootData: null,              // Store root data for navigation
    treemap: null,
    timeline: null,
    loading: true,
    error: null,
    isDemo: false,
    loaded: false,

    async init() {
      console.log('[Explore] Initializing...');

      // Load data from API
      await this.loadData();

      // Initialize timeline after DOM is ready
      this.$nextTick(() => {
        this.initTimeline();
        this.loaded = true;
      });
    },

    async loadData() {
      this.loading = true;
      this.error = null;

      try {
        const res = await fetch(`/api/explore/categories?metric=${this.metric}&timeframe=${this.timeframe}`);
        const data = await res.json();

        if (data.success) {
          this.rootData = data.data;
          this.currentView = data.data;
          this.isDemo = data.isDemo || false;
          this.breadcrumbs = [{ name: 'All Markets', value: this.calculateTotal(data.data) }];

          // Initialize or update treemap
          this.$nextTick(() => {
            this.initTreemap();
          });

          console.log('[Explore] Loaded', data.data.children?.length || 0, 'categories');
        } else {
          this.error = data.error || 'Failed to load market data';
          console.error('[Explore] API error:', this.error);
        }
      } catch (e) {
        this.error = 'Failed to connect to server. Make sure the Flask API is running.';
        console.error('[Explore] Error loading data:', e);

        // Fallback to static data if available (explore-data.js or data.js)
        const fallback = window.MARKET_CATEGORIES_DATA || (window.EXPLORE_DATA && window.EXPLORE_DATA.categories);
        if (fallback) {
          console.log('[Explore] Using fallback static data');
          this.rootData = fallback;
          this.currentView = fallback;
          this.breadcrumbs = [{ name: 'All Markets', value: this.calculateTotal(this.currentView) }];
          this.error = null;
          this.isDemo = true;

          this.$nextTick(() => {
            this.initTreemap();
          });
        }
      } finally {
        this.loading = false;
      }
    },

    initTreemap() {
      const container = document.getElementById('treemap-container');
      if (!container) {
        console.warn('[Explore] Treemap container not found');
        return;
      }

      if (!this.currentView) {
        console.warn('[Explore] No data to render');
        return;
      }

      // Create treemap instance if not exists
      if (!this.treemap) {
        this.treemap = new TreemapChart('treemap-container');
        this.treemap.setOnDrillDown((data) => this.drillDown(data));
      }

      this.treemap.render(this.currentView);
    },

    initTimeline() {
      const container = document.getElementById('timeline-chart');
      if (!container || !window.MARKET_HISTORY_DATA) {
        console.warn('[Explore] Timeline container or data not found');
        return;
      }

      this.timeline = new TimelineChart('timeline-chart');
      this.timeline.render(window.MARKET_HISTORY_DATA);
    },

    calculateTotal(data) {
      if (!data) return 0;
      if (data.children) {
        return data.children.reduce((sum, child) => sum + this.calculateTotal(child), 0);
      }
      return data.value || 0;
    },

    drillDown(node) {
      if (!node.children || node.children.length === 0) return;

      console.log('[Explore] Drilling down to:', node.name);

      this.currentView = node;
      this.breadcrumbs.push({
        name: node.name,
        value: this.calculateTotal(node)
      });

      if (this.treemap) {
        this.treemap.render(node);
      }
    },

    drillUp() {
      if (this.breadcrumbs.length <= 1) return;

      // Go back one level
      this.breadcrumbs.pop();

      // Find the data for the current level
      let data = this.rootData;
      for (let i = 1; i < this.breadcrumbs.length; i++) {
        const crumb = this.breadcrumbs[i];
        if (data.children) {
          const found = data.children.find(c => c.name === crumb.name);
          if (found) data = found;
        }
      }

      this.currentView = data;

      if (this.treemap) {
        this.treemap.render(data);
      }
    },

    goToLevel(index) {
      if (index === this.breadcrumbs.length - 1) return;

      // Remove all breadcrumbs after this index
      this.breadcrumbs = this.breadcrumbs.slice(0, index + 1);

      // Find the data for this level
      let data = this.rootData;
      for (let i = 1; i <= index; i++) {
        const crumb = this.breadcrumbs[i];
        if (data.children) {
          const found = data.children.find(c => c.name === crumb.name);
          if (found) data = found;
        }
      }

      this.currentView = data;

      if (this.treemap) {
        this.treemap.render(data);
      }
    },

    async setMetric(metric) {
      this.metric = metric;
      await this.loadData();
    },

    async setTimeframe(timeframe) {
      this.timeframe = timeframe;
      // Refetch data with new timeframe
      await this.loadData();
    },

    formatValue(value) {
      if (!value) return '';
      if (value >= 1000000000) {
        return '$' + (value / 1000000000).toFixed(1) + 'B';
      }
      if (value >= 1000000) {
        return '$' + (value / 1000000).toFixed(1) + 'M';
      }
      if (value >= 1000) {
        return '$' + (value / 1000).toFixed(1) + 'K';
      }
      return '$' + value.toFixed(0);
    },

    get dateRangeDisplay() {
      const now = new Date();
      const options = { month: 'short', day: 'numeric', year: 'numeric' };

      switch (this.timeframe) {
        case 'latest': return now.toLocaleDateString('en-US', options);
        case '1w': {
          const start = new Date(now);
          start.setDate(start.getDate() - 7);
          return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' - ' + now.toLocaleDateString('en-US', options);
        }
        case '2w': {
          const start = new Date(now);
          start.setDate(start.getDate() - 14);
          return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' - ' + now.toLocaleDateString('en-US', options);
        }
        case '1m': {
          const start = new Date(now);
          start.setMonth(start.getMonth() - 1);
          return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' - ' + now.toLocaleDateString('en-US', options);
        }
        case '6m': {
          const start = new Date(now);
          start.setMonth(start.getMonth() - 6);
          return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' - ' + now.toLocaleDateString('en-US', options);
        }
        case '1y': {
          const start = new Date(now);
          start.setFullYear(start.getFullYear() - 1);
          return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) + ' - ' + now.toLocaleDateString('en-US', options);
        }
        case 'ytd': {
          const start = new Date(now.getFullYear(), 0, 1);
          return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' - ' + now.toLocaleDateString('en-US', options);
        }
        case 'all': return 'All Time';
        default: return now.toLocaleDateString('en-US', options);
      }
    },

    get selectedDateRange() {
      const now = new Date();
      const end = now.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
      const start = new Date(now);
      start.setDate(start.getDate() - 14);
      return start.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' - ' + end;
    },

    get timelineHighlightStyle() {
      // Calculate highlight position based on timeframe
      const totalWeeks = 52;
      let weeks;

      switch (this.timeframe) {
        case 'latest': weeks = 0; break;
        case '1w': weeks = 1; break;
        case '2w': weeks = 2; break;
        case '1m': weeks = 4; break;
        case '6m': weeks = 26; break;
        case '1y': weeks = 52; break;
        case 'ytd': {
          const now = new Date();
          const startOfYear = new Date(now.getFullYear(), 0, 1);
          weeks = Math.ceil((now - startOfYear) / (7 * 24 * 60 * 60 * 1000));
          break;
        }
        case 'all': weeks = totalWeeks; break;
        default: weeks = 2;
      }

      const width = (weeks / totalWeeks) * 100;
      const right = 0;

      return {
        width: width + '%',
        right: right + '%'
      };
    }
  }));

  // Correlations Page Component (Enhancement #4)
  Alpine.data('correlations', () => ({
    tickers: [],
    tickerLabels: {},
    matrix: [],
    pairs: [],
    clusters: [],
    divergences: [],
    loading: true,
    selectedPair: null,

    async init() {
      console.log('[Correlations] Initializing...');
      await this.loadData();
    },

    async loadData() {
      this.loading = true;
      try {
        const [corrRes, divRes] = await Promise.all([
          fetch('/api/correlations').then(r => r.json()).catch(() => null),
          fetch('/api/correlations/divergences').then(r => r.json()).catch(() => null)
        ]);

        if (corrRes && corrRes.success) {
          this.tickers = corrRes.correlations.tickers || [];
          this.tickerLabels = corrRes.correlations.ticker_labels || {};
          this.matrix = corrRes.correlations.matrix || [];
          this.pairs = corrRes.correlations.pairs || [];
          this.clusters = corrRes.clusters || [];
          this.$nextTick(() => this.renderHeatmap());
        }

        if (divRes && divRes.success) {
          this.divergences = divRes.divergences || [];
        }
      } catch (e) {
        console.error('[Correlations] Error:', e);
      } finally {
        this.loading = false;
      }
    },

    highlightPair(pair) {
      this.selectedPair = pair;
    },

    renderHeatmap() {
      const container = document.getElementById('heatmap-container');
      if (!container || !this.tickers.length || typeof d3 === 'undefined') return;

      container.innerHTML = '';
      const n = this.tickers.length;
      const cellSize = Math.min(30, Math.floor(600 / n));
      const labelWidth = 120;
      const width = labelWidth + n * cellSize;
      const height = labelWidth + n * cellSize;

      const svg = d3.select('#heatmap-container')
        .append('svg')
        .attr('width', width)
        .attr('height', height);

      const colorScale = d3.scaleLinear()
        .domain([-1, 0, 1])
        .range(['#ef4444', '#1e293b', '#10b981']);

      const self = this;

      // Cells — clickable
      for (let i = 0; i < n; i++) {
        for (let j = 0; j < n; j++) {
          const corr = this.matrix[i][j];
          const labelA = this.tickerLabels[this.tickers[i]] || this.tickers[i];
          const labelB = this.tickerLabels[this.tickers[j]] || this.tickers[j];
          svg.append('rect')
            .attr('class', 'heatmap-cell')
            .attr('x', labelWidth + j * cellSize)
            .attr('y', labelWidth + i * cellSize)
            .attr('width', cellSize - 1)
            .attr('height', cellSize - 1)
            .attr('fill', colorScale(corr))
            .attr('rx', 2)
            .style('cursor', 'pointer')
            .on('click', function() {
              // Find the matching pair and scroll to table
              const pair = self.pairs.find(p =>
                (p.ticker_a === self.tickers[i] && p.ticker_b === self.tickers[j]) ||
                (p.ticker_a === self.tickers[j] && p.ticker_b === self.tickers[i])
              );
              if (pair) {
                self.selectedPair = pair;
                document.querySelector('[data-pair-table]')?.scrollIntoView({ behavior: 'smooth' });
              }
            })
            .append('title')
            .text(`${labelA} / ${labelB}: ${corr.toFixed(3)}`);
        }
      }

      // Labels — show market titles when available
      const shortLabel = (t) => {
        const label = this.tickerLabels[t] || t;
        return label.length > 16 ? label.substring(0, 16) + '..' : label;
      };
      for (let i = 0; i < n; i++) {
        svg.append('text')
          .attr('class', 'heatmap-label')
          .attr('x', labelWidth - 4)
          .attr('y', labelWidth + i * cellSize + cellSize / 2 + 3)
          .attr('text-anchor', 'end')
          .text(shortLabel(this.tickers[i]));

        svg.append('text')
          .attr('class', 'heatmap-label')
          .attr('x', labelWidth + i * cellSize + cellSize / 2)
          .attr('y', labelWidth - 4)
          .attr('text-anchor', 'middle')
          .attr('transform', `rotate(-45, ${labelWidth + i * cellSize + cellSize / 2}, ${labelWidth - 4})`)
          .text(shortLabel(this.tickers[i]));
      }
    }
  }));

  // Settings Page Component (Enhancement #8)
  // Paper Trading Page Component
  Alpine.data('paperTrading', () => ({
    summary: {},
    positions: [],
    trades: [],
    markets: [],
    marketSearch: '',
    marketResults: [],
    showMarketDropdown: false,
    selectedTicker: '',
    tradeDirection: 'yes',
    tradeQuantity: 100,
    placingTrade: false,
    closingTradeId: null,
    tradeMessage: '',
    tradeSuccess: false,
    equityChart: null,
    loading: true,

    async init() {
      console.log('[PaperTrading] Initializing...');
      await this.loadData();
      await this.loadMarkets();

      // Check for ticker in URL params (from live/markets page links)
      const params = new URLSearchParams(window.location.search);
      const ticker = params.get('ticker');
      if (ticker) {
        this.selectedTicker = ticker;
        const market = this.markets.find(m => (m.ticker || m.id) === ticker);
        if (market) {
          this.marketSearch = market.title || ticker;
        } else {
          this.marketSearch = ticker;
        }
      }
    },

    async loadData() {
      this.loading = true;
      try {
        const [summaryRes, posRes, tradesRes] = await Promise.all([
          fetch('/api/paper/summary').then(r => r.json()).catch(() => null),
          fetch('/api/paper/positions').then(r => r.json()).catch(() => null),
          fetch('/api/paper/trades?limit=100').then(r => r.json()).catch(() => null)
        ]);

        if (summaryRes && summaryRes.success) {
          this.summary = summaryRes.summary;
          this.$nextTick(() => this.initEquityChart());
        }
        if (posRes && posRes.success) {
          this.positions = posRes.positions || [];
        }
        if (tradesRes && tradesRes.success) {
          this.trades = tradesRes.trades || [];
        }
      } catch (e) {
        console.error('[PaperTrading] Error loading data:', e);
      } finally {
        this.loading = false;
      }
    },

    async loadMarkets() {
      try {
        const res = await fetch('/api/markets');
        const data = await res.json();
        if (data.success) {
          this.markets = data.markets || [];
        }
      } catch (e) {
        console.error('[PaperTrading] Error loading markets:', e);
      }
    },

    searchMarkets() {
      const q = this.marketSearch.toLowerCase().trim();
      if (!q) {
        this.marketResults = this.markets.slice(0, 10);
        return;
      }
      this.marketResults = this.markets
        .filter(m => (m.title && m.title.toLowerCase().includes(q)) || (m.ticker && m.ticker.toLowerCase().includes(q)))
        .slice(0, 10);
    },

    selectMarket(m) {
      this.selectedTicker = m.ticker || m.id;
      this.marketSearch = m.title || m.ticker;
      this.showMarketDropdown = false;
    },

    async placeTrade() {
      if (!this.selectedTicker) return;
      this.placingTrade = true;
      this.tradeMessage = '';
      try {
        const res = await fetch('/api/paper/trade', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ticker: this.selectedTicker,
            direction: this.tradeDirection,
            quantity: parseFloat(this.tradeQuantity)
          })
        });
        const data = await res.json();
        if (data.success) {
          this.tradeSuccess = true;
          this.tradeMessage = `Placed ${this.tradeDirection.toUpperCase()} trade on ${this.selectedTicker} for $${this.tradeQuantity}`;
          this.selectedTicker = '';
          this.marketSearch = '';
          await this.loadData();
        } else {
          this.tradeSuccess = false;
          this.tradeMessage = data.error || 'Failed to place trade';
        }
      } catch (e) {
        this.tradeSuccess = false;
        this.tradeMessage = 'Error placing trade: ' + e.message;
      } finally {
        this.placingTrade = false;
        setTimeout(() => this.tradeMessage = '', 5000);
      }
    },

    async closeTrade(tradeId) {
      this.closingTradeId = tradeId;
      try {
        const res = await fetch('/api/paper/close', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ trade_id: tradeId })
        });
        const data = await res.json();
        if (data.success) {
          this.tradeSuccess = true;
          this.tradeMessage = `Closed trade #${tradeId}, P&L: $${data.pnl}`;
          await this.loadData();
        } else {
          this.tradeSuccess = false;
          this.tradeMessage = data.error || 'Failed to close trade';
        }
      } catch (e) {
        this.tradeSuccess = false;
        this.tradeMessage = 'Error closing trade';
      } finally {
        this.closingTradeId = null;
        setTimeout(() => this.tradeMessage = '', 5000);
      }
    },

    async resetPortfolio() {
      if (!confirm('Reset paper portfolio? This will delete ALL paper trades and positions.')) return;
      try {
        await fetch('/api/paper/reset', { method: 'POST' });
        this.tradeSuccess = true;
        this.tradeMessage = 'Portfolio reset to $10,000';
        await this.loadData();
        setTimeout(() => this.tradeMessage = '', 3000);
      } catch (e) {
        this.tradeSuccess = false;
        this.tradeMessage = 'Error resetting portfolio';
        setTimeout(() => this.tradeMessage = '', 3000);
      }
    },

    initEquityChart() {
      const canvas = document.getElementById('equity-chart');
      if (!canvas || typeof Chart === 'undefined') return;
      const curve = this.summary.equity_curve || [];
      if (curve.length < 2) return;

      if (this.equityChart) {
        this.equityChart.destroy();
      }

      const labels = curve.map(p => new Date(p.time).toLocaleDateString());
      const values = curve.map(p => p.value);
      const initialVal = this.summary.initial_cash || 10000;

      this.equityChart = new Chart(canvas, {
        type: 'line',
        data: {
          labels,
          datasets: [{
            label: 'Portfolio Value',
            data: values,
            borderColor: values[values.length - 1] >= initialVal ? '#10b981' : '#f43f5e',
            backgroundColor: values[values.length - 1] >= initialVal ? 'rgba(16,185,129,0.1)' : 'rgba(244,63,94,0.1)',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false }
          },
          scales: {
            x: {
              ticks: { color: '#9ca3af', maxTicksLimit: 8, font: { size: 10 } },
              grid: { display: false }
            },
            y: {
              ticks: { color: '#9ca3af', callback: v => '$' + v.toLocaleString() },
              grid: { color: 'rgba(16,185,129,0.1)' }
            }
          }
        }
      });
    }
  }));

  Alpine.data('settings', () => ({
    preferences: {
      min_confidence: 0.7,
      enabled_strategies: [],
      enabled_categories: [],
      watchlist: [],
      alert_channels: ['telegram']
    },
    allStrategies: [
      { id: 'vwap-reversion', name: 'VWAP Reversion', type: 'mean-reversion' },
      { id: 'rsi-divergence', name: 'RSI Divergence', type: 'mean-reversion' },
      { id: 'momentum-breakout', name: 'Momentum Breakout', type: 'momentum' },
      { id: 'volume-spike', name: 'Volume Spike Reversal', type: 'volume' },
      { id: 'mean-reversion-bands', name: 'Bollinger Band Mean Reversion', type: 'mean-reversion' },
      { id: 'scalping-spread', name: 'Scalping Spread', type: 'scalping' },
      { id: 'breakout-consolidation', name: 'Breakout Consolidation', type: 'breakout' },
      { id: 'pairs-arbitrage', name: 'Pairs Arbitrage', type: 'arbitrage' },
      { id: 'trend-following-ema', name: 'Trend Following EMA', type: 'trend' },
      { id: 'probability-mispricing', name: 'Probability Mispricing', type: 'probability' },
      { id: 'time-decay', name: 'Time Decay Convergence', type: 'convergence' },
      { id: 'overreaction-reversion', name: 'Overreaction Reversion', type: 'mean-reversion' },
      { id: 'spread-liquidity', name: 'Spread/Liquidity', type: 'volume' },
    ],
    availableCategories: ['Economics', 'Politics', 'Crypto', 'Indices', 'Stocks', 'Weather'],
    newWatchlistTicker: '',
    retentionDays: 90,
    saveMessage: '',
    demoEmail: '',
    demoPassword: '',
    testingDemo: false,
    demoStatus: '',
    demoSuccess: false,

    async init() {
      console.log('[Settings] Initializing...');
      try {
        const token = getAuthToken();
        const res = await fetch('/api/preferences', {
          headers: {
            'Authorization': 'Bearer ' + token
          }
        });
        const data = await res.json();
        if (data.success && data.preferences) {
          this.preferences = { ...this.preferences, ...data.preferences };
          if (!this.preferences.enabled_strategies || this.preferences.enabled_strategies.length === 0) {
            this.preferences.enabled_strategies = this.allStrategies.map(s => s.id);
          }
        }
      } catch (e) {
        console.error('[Settings] Error loading preferences:', e);
        this.preferences.enabled_strategies = this.allStrategies.map(s => s.id);
      }
    },

    isStrategyEnabled(id) {
      return this.preferences.enabled_strategies.includes(id);
    },

    toggleStrategy(id) {
      const idx = this.preferences.enabled_strategies.indexOf(id);
      if (idx >= 0) {
        this.preferences.enabled_strategies.splice(idx, 1);
      } else {
        this.preferences.enabled_strategies.push(id);
      }
    },

    selectAllStrategies() {
      this.preferences.enabled_strategies = this.allStrategies.map(s => s.id);
    },

    deselectAllStrategies() {
      this.preferences.enabled_strategies = [];
    },

    toggleCategory(cat) {
      const idx = this.preferences.enabled_categories.indexOf(cat);
      if (idx >= 0) {
        this.preferences.enabled_categories.splice(idx, 1);
      } else {
        this.preferences.enabled_categories.push(cat);
      }
    },

    addToWatchlist() {
      const ticker = this.newWatchlistTicker.trim().toUpperCase();
      if (ticker && !this.preferences.watchlist.includes(ticker)) {
        this.preferences.watchlist.push(ticker);
        this.newWatchlistTicker = '';
      }
    },

    removeFromWatchlist(idx) {
      this.preferences.watchlist.splice(idx, 1);
    },

    applyPreset(preset) {
      if (preset === 'conservative') {
        this.preferences.min_confidence = 0.85;
        this.preferences.enabled_strategies = ['vwap-reversion', 'rsi-divergence', 'mean-reversion-bands', 'overreaction-reversion'];
      } else if (preset === 'moderate') {
        this.preferences.min_confidence = 0.7;
        this.preferences.enabled_strategies = this.allStrategies.map(s => s.id);
      } else if (preset === 'aggressive') {
        this.preferences.min_confidence = 0.55;
        this.preferences.enabled_strategies = this.allStrategies.map(s => s.id);
      }
    },

    async savePreferences() {
      try {
        const token = getAuthToken();
        const res = await fetch('/api/preferences', {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + token
          },
          body: JSON.stringify(this.preferences)
        });
        const data = await res.json();
        this.saveMessage = data.success ? 'Preferences saved successfully!' : 'Failed to save preferences';
        setTimeout(() => this.saveMessage = '', 3000);
      } catch (e) {
        this.saveMessage = 'Error saving preferences';
        setTimeout(() => this.saveMessage = '', 3000);
      }
    },

    async setRetention() {
      try {
        await fetch('/api/database/retention', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ days: parseInt(this.retentionDays) })
        });
        this.saveMessage = `Retention set to ${this.retentionDays} days`;
        setTimeout(() => this.saveMessage = '', 3000);
      } catch (e) {
        this.saveMessage = 'Error setting retention';
        setTimeout(() => this.saveMessage = '', 3000);
      }
    },

    async archiveSignals() {
      try {
        const res = await fetch('/api/database/archive-signals', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ days: 90 })
        });
        const data = await res.json();
        this.saveMessage = data.success ? `Archived ${data.archived_count} signals` : 'Archive failed';
        setTimeout(() => this.saveMessage = '', 3000);
      } catch (e) {
        this.saveMessage = 'Error archiving signals';
        setTimeout(() => this.saveMessage = '', 3000);
      }
    },

    async resetPaperPortfolio() {
      if (!confirm('Reset paper portfolio? This will delete all paper trades.')) return;
      try {
        await fetch('/api/paper/reset', { method: 'POST' });
        this.saveMessage = 'Paper portfolio reset';
        setTimeout(() => this.saveMessage = '', 3000);
      } catch (e) {
        this.saveMessage = 'Error resetting portfolio';
        setTimeout(() => this.saveMessage = '', 3000);
      }
    },

    async testDemoConnection() {
      this.testingDemo = true;
      this.demoStatus = '';
      try {
        const res = await fetch('/api/demo/test', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: this.demoEmail, password: this.demoPassword })
        });
        const data = await res.json();
        this.demoSuccess = data.success;
        this.demoStatus = data.success ? 'Connected to Kalshi Demo API successfully!' : (data.error || 'Connection failed');
      } catch (e) {
        this.demoSuccess = false;
        this.demoStatus = 'Error testing connection';
      } finally {
        this.testingDemo = false;
        setTimeout(() => this.demoStatus = '', 5000);
      }
    },

    async saveDemoCredentials() {
      try {
        const token = getAuthToken();
        const res = await fetch('/api/demo/credentials', {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + token
          },
          body: JSON.stringify({ email: this.demoEmail, password: this.demoPassword })
        });
        const data = await res.json();
        this.saveMessage = data.success ? 'Demo credentials saved' : 'Failed to save credentials';
        setTimeout(() => this.saveMessage = '', 3000);
      } catch (e) {
        this.saveMessage = 'Error saving credentials';
        setTimeout(() => this.saveMessage = '', 3000);
      }
    }
  }));

  // Tabs Component
  Alpine.data('tabs', (defaultTab = '') => ({
    activeTab: defaultTab,
    indicatorStyle: {},

    init() {
      this.$nextTick(() => this.updateIndicator());
    },

    setTab(tab) {
      this.activeTab = tab;
      this.$nextTick(() => this.updateIndicator());
    },

    isActive(tab) {
      return this.activeTab === tab;
    },

    updateIndicator() {
      const activeBtn = this.$el.querySelector(`[data-tab="${this.activeTab}"]`);
      if (activeBtn) {
        this.indicatorStyle = {
          left: activeBtn.offsetLeft + 'px',
          width: activeBtn.offsetWidth + 'px'
        };
      }
    }
  }));
});

// Utility: Animate numeric value
function animateValue(setter, start, end, duration, decimals = 0) {
  const startTime = performance.now();
  const diff = end - start;

  function update(currentTime) {
    const elapsed = currentTime - startTime;
    const progress = Math.min(elapsed / duration, 1);

    // Easing function (ease-out-cubic)
    const eased = 1 - Math.pow(1 - progress, 3);

    const current = start + diff * eased;
    setter(Number(current.toFixed(decimals)));

    if (progress < 1) {
      requestAnimationFrame(update);
    }
  }

  requestAnimationFrame(update);
}

// Utility: Format relative time
function formatRelativeTime(dateStr) {
  const date = new Date(dateStr);
  const now = new Date();
  const diffMs = now - date;
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return 'Just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  return `${diffDays}d ago`;
}

// Stagger animation on page load
function initStaggerAnimation() {
  const items = document.querySelectorAll('.stagger-item');
  items.forEach((item, index) => {
    item.style.animationDelay = `${index * 50}ms`;
    item.classList.add('animate-fade-in-up');
  });
}

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => {
  initStaggerAnimation();
});

// Export for use in other modules
window.animateValue = animateValue;
window.formatRelativeTime = formatRelativeTime;
