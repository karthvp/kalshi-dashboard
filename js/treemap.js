/* ===========================================
   Treemap Visualization using D3.js
   =========================================== */

class TreemapChart {
  constructor(containerId, options = {}) {
    this.containerId = containerId;
    this.container = document.getElementById(containerId);
    this.options = {
      padding: 2,
      labelPadding: 4,
      minFontSize: 10,
      maxFontSize: 16,
      animationDuration: 300,
      ...options
    };

    this.currentRoot = null;
    this.hierarchy = null;
    this.tooltip = null;
    this.breadcrumbCallback = null;
    this.width = 0;
    this.height = 0;

    this.init();
  }

  init() {
    if (!this.container) {
      console.error('[Treemap] Container not found:', this.containerId);
      return;
    }

    // Create tooltip
    this.createTooltip();

    // Initial render
    this.resize();

    // Add resize listener
    window.addEventListener('resize', () => this.resize());
  }

  createTooltip() {
    // Remove existing tooltip if any
    const existing = document.querySelector('.treemap-tooltip');
    if (existing) existing.remove();

    this.tooltip = document.createElement('div');
    this.tooltip.className = 'treemap-tooltip';
    this.tooltip.style.cssText = `
      position: fixed;
      pointer-events: none;
      opacity: 0;
      transition: opacity 0.15s ease;
      z-index: 1000;
      background: rgba(0, 0, 0, 0.9);
      color: #fff;
      padding: 12px 16px;
      border-radius: 8px;
      font-size: 14px;
      max-width: 280px;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
    `;
    document.body.appendChild(this.tooltip);
  }

  resize() {
    if (!this.container) return;

    const rect = this.container.getBoundingClientRect();
    this.width = rect.width;
    this.height = rect.height || 500;

    if (this.currentRoot) {
      this.render(this.currentRoot, false);
    }
  }

  render(data, animate = true) {
    if (!this.container || !data) return;

    this.currentRoot = data;

    // Create hierarchy
    const root = d3.hierarchy(data)
      .sum(d => d.value)
      .sort((a, b) => b.value - a.value);

    // Create treemap layout
    const treemapLayout = d3.treemap()
      .size([this.width, this.height])
      .padding(this.options.padding)
      .round(true);

    treemapLayout(root);

    // Clear container
    this.container.innerHTML = '';

    // Render nodes
    const nodes = root.children || [root];
    nodes.forEach(node => {
      this.renderNode(node, data);
    });
  }

  renderNode(node, rootData) {
    const el = document.createElement('div');
    el.className = 'treemap-node';

    const x = node.x0;
    const y = node.y0;
    const width = node.x1 - node.x0;
    const height = node.y1 - node.y0;

    // Get color
    const color = this.getNodeColor(node);
    const textColor = this.getTextColor(color);

    el.style.cssText = `
      position: absolute;
      left: ${x}px;
      top: ${y}px;
      width: ${width}px;
      height: ${height}px;
      background: ${color};
      border: 1px solid rgba(255,255,255,0.3);
      overflow: hidden;
      cursor: ${node.children ? 'pointer' : 'default'};
      transition: transform 0.15s ease, box-shadow 0.15s ease;
    `;

    // Add label
    const label = this.createLabel(node, width, height, textColor);
    if (label) {
      el.appendChild(label);
    }

    // Add hover effects
    el.addEventListener('mouseenter', (e) => this.handleMouseEnter(e, node, rootData));
    el.addEventListener('mousemove', (e) => this.handleMouseMove(e));
    el.addEventListener('mouseleave', () => this.handleMouseLeave());

    // Add click handler for drill-down
    if (node.children) {
      el.addEventListener('click', () => this.handleClick(node));
    }

    this.container.appendChild(el);

    // Render child labels if there's enough space
    if (node.children && width > 100 && height > 80) {
      this.renderChildLabels(node, x, y);
    }
  }

  renderChildLabels(parentNode, parentX, parentY) {
    const treemapLayout = d3.treemap()
      .size([parentNode.x1 - parentNode.x0, parentNode.y1 - parentNode.y0])
      .padding(2)
      .round(true);

    // Create sub-hierarchy
    const subRoot = d3.hierarchy({ children: parentNode.children.map(c => c.data) })
      .sum(d => d.value)
      .sort((a, b) => b.value - a.value);

    treemapLayout(subRoot);

    if (!subRoot.children) return;

    subRoot.children.forEach(child => {
      const width = child.x1 - child.x0;
      const height = child.y1 - child.y0;

      if (width < 40 || height < 20) return;

      const subEl = document.createElement('div');
      subEl.className = 'treemap-sublabel';

      const color = this.getNodeColor(child, parentNode);
      const textColor = this.getTextColor(color);

      subEl.style.cssText = `
        position: absolute;
        left: ${parentX + child.x0 + 2}px;
        top: ${parentY + child.y0 + 2}px;
        width: ${width - 4}px;
        height: ${height - 4}px;
        background: ${color};
        border: 1px solid rgba(255,255,255,0.2);
        overflow: hidden;
        pointer-events: none;
        font-size: ${Math.min(12, Math.max(9, width / 10))}px;
        padding: 2px 4px;
        color: ${textColor};
        display: flex;
        flex-direction: column;
        justify-content: flex-start;
      `;

      // Add child name
      const nameEl = document.createElement('div');
      nameEl.style.cssText = 'font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;';
      nameEl.textContent = child.data.name;
      subEl.appendChild(nameEl);

      // Add value if there's space
      if (height > 35) {
        const valueEl = document.createElement('div');
        valueEl.style.cssText = 'font-size: 0.85em; opacity: 0.8;';
        valueEl.textContent = this.formatValue(child.value);
        subEl.appendChild(valueEl);
      }

      this.container.appendChild(subEl);
    });
  }

  createLabel(node, width, height, textColor) {
    if (width < 50 || height < 30) return null;

    const label = document.createElement('div');
    label.className = 'treemap-label';

    const fontSize = Math.min(
      this.options.maxFontSize,
      Math.max(this.options.minFontSize, Math.min(width / 8, height / 4))
    );

    label.style.cssText = `
      padding: ${this.options.labelPadding}px;
      color: ${textColor};
      font-weight: 600;
      font-size: ${fontSize}px;
      line-height: 1.2;
    `;

    // Name
    const nameEl = document.createElement('div');
    nameEl.textContent = node.data.name;
    nameEl.style.cssText = 'white-space: nowrap; overflow: hidden; text-overflow: ellipsis;';
    label.appendChild(nameEl);

    // Value
    if (height > 50) {
      const valueEl = document.createElement('div');
      valueEl.textContent = this.formatValue(node.value);
      valueEl.style.cssText = `font-size: ${fontSize * 0.9}px; opacity: 0.9; margin-top: 2px;`;
      label.appendChild(valueEl);
    }

    return label;
  }

  getNodeColor(node, parent) {
    // Use category color or inherit from data
    const data = node.data || node;

    if (data.color) {
      return data.color;
    }

    // Get from CATEGORY_COLORS if available
    if (window.CATEGORY_COLORS && window.CATEGORY_COLORS[data.name]) {
      return window.CATEGORY_COLORS[data.name];
    }

    // Get parent color and lighten
    if (parent && parent.data && parent.data.color) {
      return this.lightenColor(parent.data.color, 0.1);
    }

    // Default colors based on category
    const colorMap = {
      'Politics': '#c8e6c9',
      'Sports': '#a5d6a7',
      'Crypto': '#e0e0e0',
      'Culture': '#fff9c4',
      'STEM': '#ffe082',
      'Economics': '#90caf9'
    };

    // Check ancestors for category
    let current = node;
    while (current) {
      if (colorMap[current.data?.name]) {
        return colorMap[current.data.name];
      }
      current = current.parent;
    }

    return '#e0e0e0';
  }

  getTextColor(bgColor) {
    // Convert hex to RGB and calculate luminance
    const hex = bgColor.replace('#', '');
    const r = parseInt(hex.substr(0, 2), 16);
    const g = parseInt(hex.substr(2, 2), 16);
    const b = parseInt(hex.substr(4, 2), 16);
    const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    return luminance > 0.6 ? '#1a1a1a' : '#ffffff';
  }

  lightenColor(color, amount) {
    const hex = color.replace('#', '');
    const r = Math.min(255, parseInt(hex.substr(0, 2), 16) + Math.round(255 * amount));
    const g = Math.min(255, parseInt(hex.substr(2, 2), 16) + Math.round(255 * amount));
    const b = Math.min(255, parseInt(hex.substr(4, 2), 16) + Math.round(255 * amount));
    return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
  }

  formatValue(value) {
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
  }

  handleMouseEnter(e, node, rootData) {
    e.currentTarget.style.transform = 'scale(1.01)';
    e.currentTarget.style.zIndex = '10';
    e.currentTarget.style.boxShadow = '0 4px 20px rgba(0, 0, 0, 0.3)';

    const total = this.calculateTotal(rootData);
    const parentTotal = node.parent ? node.parent.value : total;
    const percentOfTotal = ((node.value / total) * 100).toFixed(1);
    const percentOfParent = node.parent ? ((node.value / parentTotal) * 100).toFixed(1) : percentOfTotal;

    this.tooltip.innerHTML = `
      <div style="font-weight: 600; font-size: 14px; margin-bottom: 8px; color: #4ade80;">${node.data.name}</div>
      <div style="font-size: 24px; font-weight: 700; color: #4ade80; margin-bottom: 8px;">${this.formatValue(node.value)}</div>
      <div style="display: flex; justify-content: space-between; gap: 16px;">
        <div>
          <div style="font-size: 11px; color: #888; text-transform: uppercase;">of Total</div>
          <div style="font-size: 14px;">${percentOfTotal}%</div>
        </div>
        ${node.parent ? `
        <div>
          <div style="font-size: 11px; color: #888; text-transform: uppercase;">of ${node.parent.data.name}</div>
          <div style="font-size: 14px;">${percentOfParent}%</div>
        </div>
        ` : ''}
      </div>
      ${node.children ? '<div style="margin-top: 8px; font-size: 11px; color: #888;">Click to drill down</div>' : ''}
    `;
    this.tooltip.style.opacity = '1';
  }

  handleMouseMove(e) {
    const x = e.clientX + 15;
    const y = e.clientY + 15;

    // Keep tooltip in viewport
    const rect = this.tooltip.getBoundingClientRect();
    const maxX = window.innerWidth - rect.width - 20;
    const maxY = window.innerHeight - rect.height - 20;

    this.tooltip.style.left = Math.min(x, maxX) + 'px';
    this.tooltip.style.top = Math.min(y, maxY) + 'px';
  }

  handleMouseLeave() {
    const nodes = this.container.querySelectorAll('.treemap-node');
    nodes.forEach(node => {
      node.style.transform = '';
      node.style.zIndex = '';
      node.style.boxShadow = '';
    });
    this.tooltip.style.opacity = '0';
  }

  handleClick(node) {
    if (node.children && this.onDrillDown) {
      this.onDrillDown(node.data);
    }
  }

  calculateTotal(data) {
    if (data.children) {
      return data.children.reduce((sum, child) => sum + this.calculateTotal(child), 0);
    }
    return data.value || 0;
  }

  setOnDrillDown(callback) {
    this.onDrillDown = callback;
  }

  update(data, animate = true) {
    this.render(data, animate);
  }

  destroy() {
    if (this.tooltip) {
      this.tooltip.remove();
    }
    window.removeEventListener('resize', this.resize);
    if (this.container) {
      this.container.innerHTML = '';
    }
  }
}

// Timeline/Stacked Bar Chart for historical data
class TimelineChart {
  constructor(containerId, options = {}) {
    this.containerId = containerId;
    this.container = document.getElementById(containerId);
    this.options = {
      barWidth: 12,
      barGap: 2,
      ...options
    };

    this.init();
  }

  init() {
    if (!this.container) {
      console.error('[TimelineChart] Container not found:', this.containerId);
      return;
    }
  }

  render(data) {
    if (!this.container || !data || !data.datasets) return;

    const rect = this.container.getBoundingClientRect();
    const width = rect.width;
    const height = rect.height || 80;

    // Clear container
    this.container.innerHTML = '';

    // Create SVG
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('width', width);
    svg.setAttribute('height', height);
    svg.style.display = 'block';

    const numBars = data.labels.length;
    const barWidth = Math.max(4, (width - 40) / numBars - this.options.barGap);
    const startX = 20;

    // Calculate max total value
    let maxTotal = 0;
    for (let i = 0; i < numBars; i++) {
      let total = 0;
      data.datasets.forEach(ds => {
        total += ds.values[i] || 0;
      });
      maxTotal = Math.max(maxTotal, total);
    }

    // Draw stacked bars
    for (let i = 0; i < numBars; i++) {
      let currentY = height;

      data.datasets.forEach(dataset => {
        const value = dataset.values[i] || 0;
        const barHeight = (value / maxTotal) * (height - 10);
        currentY -= barHeight;

        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', startX + i * (barWidth + this.options.barGap));
        rect.setAttribute('y', currentY);
        rect.setAttribute('width', barWidth);
        rect.setAttribute('height', barHeight);
        rect.setAttribute('fill', dataset.color);
        rect.setAttribute('opacity', '0.8');
        svg.appendChild(rect);
      });
    }

    this.container.appendChild(svg);
  }

  update(data) {
    this.render(data);
  }

  destroy() {
    if (this.container) {
      this.container.innerHTML = '';
    }
  }
}

// Export classes
window.TreemapChart = TreemapChart;
window.TimelineChart = TimelineChart;
