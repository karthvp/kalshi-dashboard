/* ===========================================
   Kalshi Dashboard - Data Loader
   =========================================== */

/**
 * DataLoader - Utility for fetching and caching JSON data
 * Handles loading from the data/ directory with caching
 */
const DataLoader = {
  // Cache storage
  cache: new Map(),

  // Cache duration in milliseconds (5 minutes)
  cacheDuration: 5 * 60 * 1000,

  // Base path for data files
  basePath: './data/',

  /**
   * Load JSON data from a file path
   * @param {string} path - Relative path from data/ directory
   * @param {boolean} useCache - Whether to use cache (default: true)
   * @returns {Promise<Object>} Parsed JSON data
   */
  async load(path, useCache = true) {
    const fullPath = this.basePath + path;
    console.log(`[DataLoader] Loading: ${fullPath}`);

    // Check cache
    if (useCache && this.cache.has(fullPath)) {
      const cached = this.cache.get(fullPath);
      if (Date.now() - cached.timestamp < this.cacheDuration) {
        console.log(`[DataLoader] Cache hit: ${fullPath}`);
        return cached.data;
      }
    }

    try {
      const response = await fetch(fullPath);
      console.log(`[DataLoader] Response status: ${response.status} for ${fullPath}`);

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      const data = await response.json();
      console.log(`[DataLoader] Loaded successfully: ${fullPath}`, data);

      // Cache the result
      this.cache.set(fullPath, {
        data,
        timestamp: Date.now()
      });

      return data;

    } catch (error) {
      console.error(`[DataLoader] Failed to load ${fullPath}:`, error);

      // Return cached data if available (even if expired)
      if (this.cache.has(fullPath)) {
        console.warn(`[DataLoader] Returning stale cache for ${fullPath}`);
        return this.cache.get(fullPath).data;
      }

      // Return empty object as fallback
      console.warn(`[DataLoader] Returning empty object for ${fullPath}`);
      return {};
    }
  },

  /**
   * Load multiple files in parallel
   * @param {string[]} paths - Array of file paths
   * @returns {Promise<Object[]>} Array of parsed JSON data
   */
  async loadAll(paths) {
    return Promise.all(paths.map(path => this.load(path)));
  },

  /**
   * Clear the cache
   * @param {string} path - Optional specific path to clear
   */
  clearCache(path = null) {
    if (path) {
      this.cache.delete(this.basePath + path);
    } else {
      this.cache.clear();
    }
  },

  /**
   * Preload data files in the background
   * @param {string[]} paths - Array of file paths to preload
   */
  async preload(paths) {
    // Load in background without blocking
    paths.forEach(path => {
      this.load(path).catch(() => {
        // Silently fail for preload
      });
    });
  },

  /**
   * Check if data file exists
   * @param {string} path - File path to check
   * @returns {Promise<boolean>}
   */
  async exists(path) {
    try {
      const response = await fetch(this.basePath + path, { method: 'HEAD' });
      return response.ok;
    } catch {
      return false;
    }
  }
};

/**
 * DataTransformers - Utilities for transforming data for charts and display
 */
const DataTransformers = {
  /**
   * Transform trades data for display
   * @param {Object[]} trades - Raw trades array
   * @returns {Object[]} Transformed trades
   */
  transformTrades(trades) {
    return trades.map(trade => ({
      ...trade,
      pnlFormatted: this.formatCurrency(trade.pnl),
      pnlClass: trade.pnl >= 0 ? 'success' : 'danger',
      entryFormatted: this.formatPrice(trade.entryPrice),
      exitFormatted: this.formatPrice(trade.exitPrice),
      dateFormatted: this.formatDate(trade.entryTime),
      holdingPeriod: this.formatDuration(trade.entryTime, trade.exitTime)
    }));
  },

  /**
   * Transform equity data for chart
   * @param {Object[]} data - Raw equity data
   * @returns {Object[]} Chart-ready data
   */
  transformEquityForChart(data) {
    return data.map(point => ({
      time: this.parseDate(point.date),
      value: point.equity
    }));
  },

  /**
   * Transform OHLCV data for candlestick chart
   * @param {Object[]} data - Raw OHLCV data
   * @returns {Object[]} Chart-ready data
   */
  transformOHLCVForChart(data) {
    return data.map(candle => ({
      time: this.parseDate(candle.date),
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close
    }));
  },

  /**
   * Transform volume data for chart
   * @param {Object[]} data - Raw OHLCV data
   * @returns {Object[]} Chart-ready volume data
   */
  transformVolumeForChart(data) {
    return data.map(candle => ({
      time: this.parseDate(candle.date),
      value: candle.volume,
      color: candle.close >= candle.open
        ? 'rgba(16, 185, 129, 0.5)'
        : 'rgba(244, 63, 94, 0.5)'
    }));
  },

  /**
   * Extract trade markers for chart
   * @param {Object[]} trades - Trades array
   * @returns {Object} Entry and exit markers
   */
  extractTradeMarkers(trades) {
    const entries = [];
    const exits = [];

    trades.forEach(trade => {
      if (trade.entryTime && trade.entryPrice) {
        entries.push({
          time: this.parseDate(trade.entryTime),
          position: 'belowBar',
          color: '#10b981',
          shape: 'arrowUp',
          text: trade.direction === 'long' ? 'L' : 'S',
          id: `entry-${trade.id}`
        });
      }

      if (trade.exitTime && trade.exitPrice) {
        exits.push({
          time: this.parseDate(trade.exitTime),
          position: 'aboveBar',
          color: trade.pnl >= 0 ? '#10b981' : '#f43f5e',
          shape: 'arrowDown',
          text: this.formatCurrency(trade.pnl, true),
          id: `exit-${trade.id}`
        });
      }
    });

    return { entries, exits };
  },

  /**
   * Calculate summary statistics
   * @param {Object[]} trades - Trades array
   * @returns {Object} Summary statistics
   */
  calculateStats(trades) {
    if (!trades.length) return {};

    const wins = trades.filter(t => t.pnl > 0);
    const losses = trades.filter(t => t.pnl <= 0);

    const totalPnL = trades.reduce((sum, t) => sum + t.pnl, 0);
    const avgWin = wins.length ? wins.reduce((sum, t) => sum + t.pnl, 0) / wins.length : 0;
    const avgLoss = losses.length ? losses.reduce((sum, t) => sum + t.pnl, 0) / losses.length : 0;

    const maxWin = wins.length ? Math.max(...wins.map(t => t.pnl)) : 0;
    const maxLoss = losses.length ? Math.min(...losses.map(t => t.pnl)) : 0;

    return {
      totalTrades: trades.length,
      winCount: wins.length,
      lossCount: losses.length,
      winRate: (wins.length / trades.length * 100).toFixed(1),
      totalPnL: totalPnL.toFixed(2),
      avgWin: avgWin.toFixed(2),
      avgLoss: avgLoss.toFixed(2),
      maxWin: maxWin.toFixed(2),
      maxLoss: maxLoss.toFixed(2),
      profitFactor: avgLoss !== 0 ? Math.abs(avgWin / avgLoss).toFixed(2) : 'N/A'
    };
  },

  // Formatting helpers
  formatCurrency(value, short = false) {
    const prefix = value >= 0 ? '+' : '';
    const formatted = Math.abs(value).toLocaleString('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: short ? 0 : 2,
      maximumFractionDigits: short ? 0 : 2
    });
    return prefix + (value < 0 ? '-' : '') + formatted.replace('$', '$');
  },

  formatPrice(value) {
    if (value >= 1) {
      return '$' + value.toFixed(2);
    }
    // For Kalshi prices (0-1 range, representing cents)
    return (value * 100).toFixed(1) + '¢';
  },

  formatPercent(value) {
    return value.toFixed(1) + '%';
  },

  formatDate(dateStr) {
    return new Date(dateStr).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric'
    });
  },

  formatDateTime(dateStr) {
    return new Date(dateStr).toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    });
  },

  formatDuration(start, end) {
    const ms = new Date(end) - new Date(start);
    const hours = Math.floor(ms / (1000 * 60 * 60));
    const minutes = Math.floor((ms % (1000 * 60 * 60)) / (1000 * 60));

    if (hours > 24) {
      const days = Math.floor(hours / 24);
      return `${days}d ${hours % 24}h`;
    }
    return `${hours}h ${minutes}m`;
  },

  parseDate(dateStr) {
    // Convert to Unix timestamp for Lightweight Charts
    return Math.floor(new Date(dateStr).getTime() / 1000);
  }
};

// Export for use in other modules
window.DataLoader = DataLoader;
window.DataTransformers = DataTransformers;
