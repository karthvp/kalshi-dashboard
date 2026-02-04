/* ===========================================
   Kalshi Dashboard - Main App (Alpine.js)
   =========================================== */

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
      activeMarkets: 0,
      targetActiveMarkets: 0,
      bestStrategy: '-'
    },
    strategies: [],
    recommendations: [],
    loaded: false,

    async init() {
      console.log('[Dashboard] Initializing...');
      try {
        const [latest, strategiesData, recommended] = await Promise.all([
          DataLoader.load('results/latest.json'),
          DataLoader.load('strategies.json'),
          DataLoader.load('markets/recommended.json')
        ]);

        console.log('[Dashboard] Data loaded:', { latest, strategiesData, recommended });

        // Set target values for animation
        this.kpis.targetPnL = latest.totalPnL || 0;
        this.kpis.targetWinRate = latest.winRate || 0;
        this.kpis.targetActiveMarkets = latest.activeMarkets || 0;
        this.kpis.bestStrategy = latest.bestStrategy || '-';

        this.strategies = strategiesData.strategies || [];
        this.recommendations = (recommended.markets || []).slice(0, 6);

        console.log('[Dashboard] Strategies:', this.strategies.length, 'Recommendations:', this.recommendations.length);

        // Trigger counter animations
        this.$nextTick(() => {
          this.animateCounters();
          this.loaded = true;
        });

        // Update last updated time
        Alpine.store('app').setLastUpdated(latest.lastUpdated);

      } catch (error) {
        console.error('[Dashboard] Failed to load data:', error);
        this.loaded = true; // Show empty state rather than loading forever
      }
    },

    animateCounters() {
      // Animate P&L
      animateValue(
        val => this.kpis.totalPnL = val,
        0,
        this.kpis.targetPnL,
        1500,
        2
      );

      // Animate Win Rate
      animateValue(
        val => this.kpis.winRate = val,
        0,
        this.kpis.targetWinRate,
        1500,
        1
      );

      // Animate Active Markets
      animateValue(
        val => this.kpis.activeMarkets = Math.round(val),
        0,
        this.kpis.targetActiveMarkets,
        1000,
        0
      );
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
    filter: 'all',
    expandedId: null,
    loaded: false,
    error: null,

    async init() {
      console.log('[Strategies] Initializing...');
      try {
        const data = await DataLoader.load('strategies.json');
        console.log('[Strategies] Data loaded:', data);
        this.strategies = data.strategies || [];
        if (this.strategies.length === 0) {
          this.error = 'No strategies found in data';
          console.warn('[Strategies] No strategies in data');
        }
        this.loaded = true;
        console.log('[Strategies] Loaded', this.strategies.length, 'strategies');
      } catch (error) {
        console.error('[Strategies] Failed to load:', error);
        this.error = error.message;
        this.loaded = true;
      }
    },

    get filteredStrategies() {
      if (this.filter === 'all') return this.strategies;
      return this.strategies.filter(s => s.type === this.filter);
    },

    get strategyTypes() {
      const types = [...new Set(this.strategies.map(s => s.type))];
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
    }
  }));

  // Markets Page Component
  Alpine.data('markets', () => ({
    activeMarkets: [],
    recommendedMarkets: [],
    activeTab: '24h',
    sortBy: 'volume',
    sortDir: 'desc',
    loaded: false,

    async init() {
      try {
        const [active, recommended] = await Promise.all([
          DataLoader.load('markets/active.json'),
          DataLoader.load('markets/recommended.json')
        ]);

        this.activeMarkets = active.markets || [];
        this.recommendedMarkets = recommended.markets || [];
        this.loaded = true;
      } catch (error) {
        console.error('Failed to load markets:', error);
      }
    },

    get filteredMarkets() {
      let markets = this.activeMarkets.filter(m => {
        const hoursToExpiry = (new Date(m.expiresAt) - new Date()) / (1000 * 60 * 60);
        switch (this.activeTab) {
          case '24h': return hoursToExpiry <= 24;
          case '7d': return hoursToExpiry <= 168;
          case '30d': return hoursToExpiry <= 720;
          default: return true;
        }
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
    metrics: {},
    trades: [],
    equityData: [],
    ohlcvData: [],
    selectedTradeId: null,
    exitReasons: [],
    loaded: false,

    async init() {
      try {
        const [latest, trades, equity, ohlcv] = await Promise.all([
          DataLoader.load('results/latest.json'),
          DataLoader.load('results/trades.json'),
          DataLoader.load('results/equity.json'),
          DataLoader.load('sample/ohlcv.json')
        ]);

        this.metrics = latest;
        this.trades = trades.trades || [];
        this.equityData = equity.data || [];
        this.ohlcvData = ohlcv.data || [];
        this.exitReasons = this.calculateExitReasons();
        this.loaded = true;

        // Initialize charts after data loads
        this.$nextTick(() => {
          if (window.chartManager) {
            window.chartManager.initBacktestCharts(
              this.ohlcvData,
              this.trades,
              this.equityData
            );
          }
        });

      } catch (error) {
        console.error('Failed to load backtest data:', error);
      }
    },

    calculateExitReasons() {
      const reasons = {};
      this.trades.forEach(t => {
        const reason = t.exitReason || 'Unknown';
        reasons[reason] = (reasons[reason] || 0) + 1;
      });

      return Object.entries(reasons).map(([reason, count]) => ({
        reason,
        count,
        percentage: (count / this.trades.length * 100).toFixed(1)
      }));
    },

    selectTrade(id) {
      this.selectedTradeId = this.selectedTradeId === id ? null : id;

      // Highlight on chart
      if (window.chartManager && this.selectedTradeId) {
        const trade = this.trades.find(t => t.id === id);
        if (trade) {
          window.chartManager.highlightTrade(trade);
        }
      }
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
    }
  }));

  // Comparison Page Component
  Alpine.data('comparison', () => ({
    comparison: [],
    sortBy: 'totalReturn',
    sortDir: 'desc',
    loaded: false,

    async init() {
      try {
        const data = await DataLoader.load('results/comparison.json');
        // Transform snake_case to camelCase
        this.comparison = (data.strategies || []).map(s => ({
          id: s.id,
          name: s.name,
          totalTrades: s.total_trades || 0,
          winRate: s.win_rate || 0,
          totalReturn: s.total_return_pct || 0,
          maxDrawdown: -(s.max_drawdown_pct || 0),
          sharpeRatio: s.sharpe_ratio || 0,
          profitFactor: s.profit_factor || (s.win_rate > 50 ? (s.win_rate / (100 - s.win_rate)) : 0.5)
        }));
        this.loaded = true;
      } catch (error) {
        console.error('Failed to load comparison data:', error);
      }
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
