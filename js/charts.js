/* ===========================================
   Kalshi Dashboard - Charts Module
   Using Lightweight Charts by TradingView
   =========================================== */

/**
 * ChartManager - Manages all chart instances and their configurations
 */
class ChartManager {
  constructor() {
    this.charts = new Map();
    this.theme = document.documentElement.getAttribute('data-theme') || 'dark';
  }

  /**
   * Get theme-aware chart options
   */
  getThemeOptions() {
    const isDark = this.theme === 'dark';

    return {
      layout: {
        background: { type: 'solid', color: isDark ? '#0a0f0a' : '#ffffff' },
        textColor: isDark ? '#9ca3af' : '#6b7280'
      },
      grid: {
        vertLines: { color: isDark ? 'rgba(16, 185, 129, 0.1)' : 'rgba(5, 150, 105, 0.1)' },
        horzLines: { color: isDark ? 'rgba(16, 185, 129, 0.1)' : 'rgba(5, 150, 105, 0.1)' }
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
        vertLine: {
          color: isDark ? '#10b981' : '#059669',
          width: 1,
          style: LightweightCharts.LineStyle.Dashed
        },
        horzLine: {
          color: isDark ? '#10b981' : '#059669',
          width: 1,
          style: LightweightCharts.LineStyle.Dashed
        }
      },
      rightPriceScale: {
        borderColor: isDark ? 'rgba(16, 185, 129, 0.2)' : 'rgba(5, 150, 105, 0.2)'
      },
      timeScale: {
        borderColor: isDark ? 'rgba(16, 185, 129, 0.2)' : 'rgba(5, 150, 105, 0.2)',
        timeVisible: true,
        secondsVisible: false
      }
    };
  }

  /**
   * Create an equity curve chart
   */
  createEquityChart(containerId, data) {
    const container = document.getElementById(containerId);
    if (!container) return null;

    // Clear existing chart
    container.innerHTML = '';

    const chart = LightweightCharts.createChart(container, {
      ...this.getThemeOptions(),
      width: container.clientWidth,
      height: 300,
      handleScroll: true,
      handleScale: true
    });

    // Create area series for equity curve - Emerald with gold accent
    const areaSeries = chart.addAreaSeries({
      lineColor: '#10b981',
      topColor: 'rgba(16, 185, 129, 0.4)',
      bottomColor: 'rgba(251, 191, 36, 0.05)',
      lineWidth: 2,
      crosshairMarkerVisible: true,
      crosshairMarkerRadius: 4
    });

    // Transform and set data
    const chartData = data.map(point => ({
      time: typeof point.date === 'string' ?
        Math.floor(new Date(point.date).getTime() / 1000) : point.date,
      value: point.equity || point.value
    }));

    areaSeries.setData(chartData);

    // Fit content
    chart.timeScale().fitContent();

    // Handle resize
    const resizeObserver = new ResizeObserver(entries => {
      for (const entry of entries) {
        chart.applyOptions({ width: entry.contentRect.width });
      }
    });
    resizeObserver.observe(container);

    // Store reference
    this.charts.set(containerId, {
      chart,
      series: { area: areaSeries },
      resizeObserver
    });

    return chart;
  }

  /**
   * Create a candlestick chart with trade markers
   */
  createCandlestickChart(containerId, ohlcvData, trades = []) {
    const container = document.getElementById(containerId);
    if (!container) return null;

    // Clear existing chart
    container.innerHTML = '';

    const chart = LightweightCharts.createChart(container, {
      ...this.getThemeOptions(),
      width: container.clientWidth,
      height: 400
    });

    // Create candlestick series
    const candleSeries = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#f43f5e',
      borderUpColor: '#10b981',
      borderDownColor: '#f43f5e',
      wickUpColor: '#10b981',
      wickDownColor: '#f43f5e'
    });

    // Transform OHLCV data
    const candleData = ohlcvData.map(candle => ({
      time: typeof candle.date === 'string' ?
        Math.floor(new Date(candle.date).getTime() / 1000) : candle.date,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close
    }));

    candleSeries.setData(candleData);

    // Create volume series
    const volumeSeries = chart.addHistogramSeries({
      color: '#fbbf24',
      priceFormat: { type: 'volume' },
      priceScaleId: '',
      scaleMargins: { top: 0.8, bottom: 0 }
    });

    const volumeData = ohlcvData.map(candle => ({
      time: typeof candle.date === 'string' ?
        Math.floor(new Date(candle.date).getTime() / 1000) : candle.date,
      value: candle.volume,
      color: candle.close >= candle.open ?
        'rgba(16, 185, 129, 0.5)' : 'rgba(244, 63, 94, 0.5)'
    }));

    volumeSeries.setData(volumeData);

    // Add trade markers
    if (trades.length > 0) {
      const markers = this.createTradeMarkers(trades);
      candleSeries.setMarkers(markers);
    }

    // Fit content
    chart.timeScale().fitContent();

    // Handle resize
    const resizeObserver = new ResizeObserver(entries => {
      for (const entry of entries) {
        chart.applyOptions({ width: entry.contentRect.width });
      }
    });
    resizeObserver.observe(container);

    // Store reference
    this.charts.set(containerId, {
      chart,
      series: { candle: candleSeries, volume: volumeSeries },
      resizeObserver,
      trades
    });

    return chart;
  }

  /**
   * Create trade markers from trades array
   */
  createTradeMarkers(trades) {
    const markers = [];

    trades.forEach(trade => {
      // Entry marker
      if (trade.entryTime && trade.entryPrice) {
        markers.push({
          time: typeof trade.entryTime === 'string' ?
            Math.floor(new Date(trade.entryTime).getTime() / 1000) : trade.entryTime,
          position: 'belowBar',
          color: '#10b981',
          shape: 'arrowUp',
          text: trade.direction === 'long' ? 'BUY' : 'SHORT',
          size: 1
        });
      }

      // Exit marker
      if (trade.exitTime && trade.exitPrice) {
        const isProfit = trade.pnl >= 0;
        markers.push({
          time: typeof trade.exitTime === 'string' ?
            Math.floor(new Date(trade.exitTime).getTime() / 1000) : trade.exitTime,
          position: 'aboveBar',
          color: isProfit ? '#10b981' : '#f43f5e',
          shape: 'arrowDown',
          text: isProfit ? `+$${trade.pnl.toFixed(0)}` : `-$${Math.abs(trade.pnl).toFixed(0)}`,
          size: 1
        });
      }
    });

    // Sort markers by time
    markers.sort((a, b) => a.time - b.time);

    return markers;
  }

  /**
   * Create a sparkline chart
   */
  createSparkline(containerId, data, color = '#10b981') {
    const container = document.getElementById(containerId);
    if (!container) return null;

    container.innerHTML = '';

    const chart = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: 40,
      layout: {
        background: { type: 'solid', color: 'transparent' },
        textColor: 'transparent'
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { visible: false }
      },
      rightPriceScale: { visible: false },
      timeScale: { visible: false },
      crosshair: { mode: LightweightCharts.CrosshairMode.Hidden },
      handleScroll: false,
      handleScale: false
    });

    const lineSeries = chart.addLineSeries({
      color: color,
      lineWidth: 2,
      crosshairMarkerVisible: false,
      lastValueVisible: false,
      priceLineVisible: false
    });

    const chartData = data.map((value, index) => ({
      time: index,
      value: value
    }));

    lineSeries.setData(chartData);
    chart.timeScale().fitContent();

    this.charts.set(containerId, { chart, series: { line: lineSeries } });

    return chart;
  }

  /**
   * Create a horizontal bar chart for comparison
   */
  createBarChart(containerId, data) {
    const container = document.getElementById(containerId);
    if (!container) return null;

    container.innerHTML = '';

    // Using pure HTML/CSS for bar chart (simpler for horizontal bars)
    const maxValue = Math.max(...data.map(d => Math.abs(d.value)));

    const html = data.map((item, index) => {
      const width = (Math.abs(item.value) / maxValue) * 100;
      const isPositive = item.value >= 0;
      const barClass = isPositive ? 'success' : 'danger';

      return `
        <div class="bar-chart-item stagger-item" style="animation-delay: ${index * 50}ms">
          <div class="bar-chart-label">${item.name}</div>
          <div class="bar-chart-bar-container">
            <div class="bar-chart-bar ${barClass}" style="width: ${width}%"></div>
          </div>
          <div class="bar-chart-value font-mono ${isPositive ? 'text-success' : 'text-danger'}">
            ${isPositive ? '+' : ''}${item.value.toFixed(1)}%
          </div>
        </div>
      `;
    }).join('');

    container.innerHTML = `<div class="bar-chart">${html}</div>`;

    // Add styles if not already present
    if (!document.getElementById('bar-chart-styles')) {
      const style = document.createElement('style');
      style.id = 'bar-chart-styles';
      style.textContent = `
        .bar-chart { display: flex; flex-direction: column; gap: 12px; }
        .bar-chart-item { display: flex; align-items: center; gap: 12px; }
        .bar-chart-label { width: 120px; font-size: 14px; color: var(--text-secondary); }
        .bar-chart-bar-container { flex: 1; height: 24px; background: var(--bg-tertiary); border-radius: 4px; overflow: hidden; }
        .bar-chart-bar { height: 100%; border-radius: 4px; transition: width 0.8s ease-out; }
        .bar-chart-bar.success { background: linear-gradient(90deg, var(--emerald-500), var(--emerald-400)); }
        .bar-chart-bar.danger { background: linear-gradient(90deg, var(--rose-500), var(--rose-400)); }
        .bar-chart-value { width: 80px; text-align: right; font-size: 14px; font-weight: 600; }
      `;
      document.head.appendChild(style);
    }
  }

  /**
   * Initialize backtest charts
   */
  initBacktestCharts(ohlcvData, trades, equityData) {
    // Create candlestick chart
    if (ohlcvData.length > 0) {
      this.createCandlestickChart('candlestick-chart', ohlcvData, trades);
    }

    // Create equity chart
    if (equityData.length > 0) {
      this.createEquityChart('equity-chart', equityData);
    }
  }

  /**
   * Create a live chart for real-time market data
   */
  createLiveChart(containerId, ohlcvData, signals = []) {
    const container = document.getElementById(containerId);
    if (!container) return null;

    // Clear existing chart
    container.innerHTML = '';

    const chart = LightweightCharts.createChart(container, {
      ...this.getThemeOptions(),
      width: container.clientWidth,
      height: 400,
      handleScroll: true,
      handleScale: true
    });

    // Create candlestick series
    const candleSeries = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#f43f5e',
      borderUpColor: '#10b981',
      borderDownColor: '#f43f5e',
      wickUpColor: '#10b981',
      wickDownColor: '#f43f5e'
    });

    // Transform OHLCV data
    const candleData = ohlcvData.map(candle => ({
      time: typeof candle.date === 'string' ?
        Math.floor(new Date(candle.date).getTime() / 1000) : candle.date,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close
    }));

    candleSeries.setData(candleData);

    // Add signal markers
    if (signals.length > 0) {
      const markers = this.createSignalMarkers(signals);
      candleSeries.setMarkers(markers);
    }

    // Fit content and scroll to end
    chart.timeScale().fitContent();
    chart.timeScale().scrollToRealTime();

    // Handle resize
    const resizeObserver = new ResizeObserver(entries => {
      for (const entry of entries) {
        chart.applyOptions({ width: entry.contentRect.width });
      }
    });
    resizeObserver.observe(container);

    // Store reference
    this.charts.set(containerId, {
      chart,
      series: { candle: candleSeries },
      resizeObserver,
      signals
    });

    return chart;
  }

  /**
   * Create markers from signals array
   */
  createSignalMarkers(signals) {
    const markers = [];

    signals.forEach(signal => {
      const isBuy = signal.type === 'BUY';
      markers.push({
        time: typeof signal.time === 'string' ?
          Math.floor(new Date(signal.time).getTime() / 1000) : signal.time,
        position: isBuy ? 'belowBar' : 'aboveBar',
        color: isBuy ? '#10b981' : '#f43f5e',
        shape: isBuy ? 'arrowUp' : 'arrowDown',
        text: signal.type,
        size: 1
      });
    });

    // Sort markers by time
    markers.sort((a, b) => a.time - b.time);

    return markers;
  }

  /**
   * Update live chart markers
   */
  updateLiveMarkers(signals) {
    const chartRef = this.charts.get('live-chart');
    if (!chartRef || !chartRef.series.candle) return;

    const markers = this.createSignalMarkers(signals);
    chartRef.series.candle.setMarkers(markers);
    chartRef.signals = signals;
  }

  /**
   * Append new data point to live chart
   */
  appendLiveData(candle) {
    const chartRef = this.charts.get('live-chart');
    if (!chartRef || !chartRef.series.candle) return;

    const data = {
      time: typeof candle.date === 'string' ?
        Math.floor(new Date(candle.date).getTime() / 1000) : candle.date,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close
    };

    chartRef.series.candle.update(data);
  }

  /**
   * Highlight a specific trade on the chart
   */
  highlightTrade(trade) {
    const chartRef = this.charts.get('candlestick-chart');
    if (!chartRef) return;

    const { chart } = chartRef;

    // Scroll to trade time
    const time = typeof trade.entryTime === 'string' ?
      Math.floor(new Date(trade.entryTime).getTime() / 1000) : trade.entryTime;

    chart.timeScale().scrollToPosition(-5, true);

    // You could also implement marker highlighting here
  }

  /**
   * Update all charts to new theme
   */
  updateTheme(theme) {
    this.theme = theme;
    const options = this.getThemeOptions();

    this.charts.forEach((chartRef) => {
      if (chartRef.chart) {
        chartRef.chart.applyOptions(options);
      }
    });
  }

  /**
   * Destroy a specific chart
   */
  destroy(containerId) {
    const chartRef = this.charts.get(containerId);
    if (chartRef) {
      if (chartRef.resizeObserver) {
        chartRef.resizeObserver.disconnect();
      }
      if (chartRef.chart) {
        chartRef.chart.remove();
      }
      this.charts.delete(containerId);
    }
  }

  /**
   * Destroy all charts
   */
  destroyAll() {
    this.charts.forEach((_, containerId) => {
      this.destroy(containerId);
    });
  }
}

// Create global instance only if LightweightCharts is available
if (typeof LightweightCharts !== 'undefined') {
  window.chartManager = new ChartManager();

  // Clean up on page unload
  window.addEventListener('beforeunload', () => {
    window.chartManager.destroyAll();
  });
} else {
  console.warn('[ChartManager] LightweightCharts library not loaded - charts will be disabled');
  // Create a stub chartManager that does nothing
  window.chartManager = {
    charts: new Map(),
    createEquityChart: () => null,
    createCandlestickChart: () => null,
    createSparkline: () => null,
    createBarChart: () => null,
    initBacktestCharts: () => null,
    highlightTrade: () => null,
    updateTheme: () => null,
    destroy: () => null,
    destroyAll: () => null
  };
}
