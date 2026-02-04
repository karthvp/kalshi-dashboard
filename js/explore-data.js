/* ===========================================
   Explore Markets - Color Mapping & Fallback Data
   Used for treemap visualization styling
   =========================================== */

// Historical data for timeline chart (weekly aggregated)
const MARKET_HISTORY_DATA = {
  labels: generateDateLabels(52), // Last 52 weeks
  datasets: [
    {
      name: "Politics",
      color: "#81c784",
      values: generateRandomTrend(52, 280000000, 340000000, 0.8)
    },
    {
      name: "Sports",
      color: "#a5d6a7",
      values: generateRandomTrend(52, 220000000, 280000000, 0.7)
    },
    {
      name: "Crypto",
      color: "#bdbdbd",
      values: generateRandomTrend(52, 40000000, 70000000, 0.9)
    },
    {
      name: "Culture",
      color: "#fff59d",
      values: generateRandomTrend(52, 30000000, 45000000, 0.6)
    },
    {
      name: "STEM",
      color: "#ffe082",
      values: generateRandomTrend(52, 10000000, 18000000, 0.5)
    },
    {
      name: "Economics",
      color: "#90caf9",
      values: generateRandomTrend(52, 10000000, 16000000, 0.4)
    }
  ]
};


// Helper function to generate date labels
function generateDateLabels(weeks) {
  const labels = [];
  const now = new Date();
  for (let i = weeks - 1; i >= 0; i--) {
    const date = new Date(now);
    date.setDate(date.getDate() - (i * 7));
    labels.push(date.toISOString().split('T')[0]);
  }
  return labels;
}

// Helper function to generate random trend data
function generateRandomTrend(points, min, max, volatility) {
  const values = [];
  let current = (min + max) / 2;

  for (let i = 0; i < points; i++) {
    const trend = (max - min) * 0.01 * (Math.random() - 0.3); // Slight upward bias
    const noise = (max - min) * volatility * 0.1 * (Math.random() - 0.5);
    current = Math.max(min, Math.min(max, current + trend + noise));
    values.push(Math.round(current));
  }

  return values;
}

// Category color mapping
const CATEGORY_COLORS = {
  'Politics': '#c8e6c9',
  'Sports': '#a5d6a7',
  'Crypto': '#e0e0e0',
  'Culture': '#fff9c4',
  'STEM': '#ffe082',
  'Economics': '#90caf9',
  // Subcategory colors
  'US Elections': '#81c784',
  'Foreign Policy': '#a5d6a7',
  'Appointments': '#c8e6c9',
  'Football': '#81c784',
  'Basketball': '#a5d6a7',
  'Soccer': '#c8e6c9',
  'Bitcoin': '#bdbdbd',
  'Ethereum': '#e0e0e0',
  'Movies': '#fff59d',
  'TV': '#fff9c4',
  'Climate and Weather': '#ffe082',
  'Artificial Intelligence': '#ffcc80',
  'Fed Policy': '#90caf9',
  'Inflation': '#bbdefb'
};

// Get color for a category/subcategory
function getCategoryColor(name, parentName) {
  if (CATEGORY_COLORS[name]) {
    return CATEGORY_COLORS[name];
  }
  if (parentName && CATEGORY_COLORS[parentName]) {
    // Lighten parent color for children
    return CATEGORY_COLORS[parentName];
  }
  return '#e0e0e0'; // Default gray
}

// Calculate totals
function calculateTotal(data) {
  if (data.value && !data.children) {
    return data.value;
  }
  if (data.children) {
    return data.children.reduce((sum, child) => sum + calculateTotal(child), 0);
  }
  return data.value || 0;
}

// Export data
window.MARKET_HISTORY_DATA = MARKET_HISTORY_DATA;
window.CATEGORY_COLORS = CATEGORY_COLORS;
window.getCategoryColor = getCategoryColor;
window.calculateTotal = calculateTotal;
