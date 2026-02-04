/* ===========================================
   Explore Markets - Hierarchical Data
   Market categories with open interest/volume
   =========================================== */

// Main hierarchical data structure
const MARKET_CATEGORIES_DATA = {
  name: "All Markets",
  children: [
    {
      name: "Politics",
      value: 323400000,
      color: "#c8e6c9",
      children: [
        {
          name: "US Elections",
          value: 156200000,
          children: [
            { name: "Dem Presidential Nominee", value: 42500000 },
            { name: "US Presidential Election", value: 38900000 },
            { name: "GOP Presidential Nominee", value: 35200000 },
            { name: "Presidential Winner", value: 28400000 },
            { name: "+48 others", value: 11200000 }
          ]
        },
        {
          name: "Foreign Policy",
          value: 48600000,
          children: [
            { name: "Leader Transition", value: 18200000 },
            { name: "Ceasefire", value: 12400000 },
            { name: "US-Iran Relations", value: 9800000 },
            { name: "Military", value: 8200000 }
          ]
        },
        {
          name: "Appointments",
          value: 62400000,
          children: [
            { name: "Nomination", value: 28500000 },
            { name: "Leader Transition", value: 18700000 },
            { name: "Fed Chair", value: 8900000 },
            { name: "Government Shutdown", value: 6300000 }
          ]
        },
        {
          name: "Election",
          value: 31200000,
          children: [
            { name: "China-Taiwan", value: 12400000 },
            { name: "International Elections", value: 10200000 },
            { name: "Transition", value: 8600000 }
          ]
        },
        {
          name: "Conflict",
          value: 15800000,
          children: [
            { name: "Justice", value: 6200000 },
            { name: "Policy", value: 5400000 },
            { name: "Israel", value: 4200000 }
          ]
        },
        {
          name: "Executive",
          value: 9200000,
          children: [
            { name: "Executive Orders", value: 5800000 },
            { name: "Administration", value: 3400000 }
          ]
        }
      ]
    },
    {
      name: "Sports",
      value: 258500000,
      color: "#c8e6c9",
      children: [
        {
          name: "Football",
          value: 142800000,
          children: [
            { name: "Super Bowl Champion", value: 58200000 },
            { name: "NFL MVP", value: 24500000 },
            { name: "NFL Coach of Year", value: 18700000 },
            { name: "NFL Defensive POY", value: 15200000 },
            { name: "NFL Anytime TD", value: 12400000 },
            { name: "NFL First TD", value: 8800000 },
            { name: "NFL Total Points", value: 5000000 }
          ]
        },
        {
          name: "Basketball",
          value: 52400000,
          children: [
            { name: "NBA Champion", value: 28600000 },
            { name: "NBA Game", value: 15200000 },
            { name: "March Madness", value: 8600000 }
          ]
        },
        {
          name: "Soccer",
          value: 28600000,
          children: [
            { name: "Soccer Spread", value: 12400000 },
            { name: "Soccer Game", value: 9800000 },
            { name: "EPL", value: 6400000 }
          ]
        },
        {
          name: "Golf",
          value: 18200000,
          children: [
            { name: "PGA Tour", value: 10200000 },
            { name: "Masters", value: 8000000 }
          ]
        },
        {
          name: "Hockey",
          value: 9800000,
          children: [
            { name: "NHL Game", value: 5200000 },
            { name: "Stanley Cup", value: 4600000 }
          ]
        },
        {
          name: "Tennis",
          value: 6700000,
          children: [
            { name: "Grand Slam", value: 4200000 },
            { name: "ATP Tour", value: 2500000 }
          ]
        }
      ]
    },
    {
      name: "Crypto",
      value: 56900000,
      color: "#e0e0e0",
      children: [
        {
          name: "Bitcoin",
          value: 32400000,
          children: [
            { name: "Bitcoin Price", value: 18500000 },
            { name: "Bitcoin ETF", value: 8200000 },
            { name: "Altcoin Prices", value: 5700000 }
          ]
        },
        {
          name: "Ethereum",
          value: 15800000,
          children: [
            { name: "ETH Price", value: 9200000 },
            { name: "ETH Staking", value: 6600000 }
          ]
        },
        {
          name: "Solana",
          value: 8700000,
          children: [
            { name: "SOL Price", value: 5400000 },
            { name: "SOL Ecosystem", value: 3300000 }
          ]
        }
      ]
    },
    {
      name: "Culture",
      value: 37300000,
      color: "#fff9c4",
      children: [
        {
          name: "Movies",
          value: 15200000,
          children: [
            { name: "Box Office", value: 8400000 },
            { name: "Awards", value: 6800000 }
          ]
        },
        {
          name: "TV",
          value: 9800000,
          children: [
            { name: "Streaming", value: 5200000 },
            { name: "Ratings", value: 4600000 }
          ]
        },
        {
          name: "Academy Awards",
          value: 7200000,
          children: [
            { name: "Best Picture", value: 4800000 },
            { name: "Best Actor", value: 2400000 }
          ]
        },
        {
          name: "Music",
          value: 5100000,
          children: [
            { name: "Grammy Awards", value: 3200000 },
            { name: "Billboard", value: 1900000 }
          ]
        }
      ]
    },
    {
      name: "STEM",
      value: 14400000,
      color: "#fff9c4",
      children: [
        {
          name: "Climate and Weather",
          value: 5900000,
          children: [
            { name: "Austin Temperature", value: 730000 },
            { name: "NYC Snow", value: 620000 },
            { name: "Miami Temperature", value: 392000 },
            { name: "London Temperature", value: 301500 },
            { name: "NYC Temperature", value: 482000 },
            { name: "LA Temperature", value: 460600 },
            { name: "Chicago Temperature", value: 276600 },
            { name: "NYC Snow", value: 248900 },
            { name: "DC Temperature", value: 291000 },
            { name: "+21 others", value: 1196400 }
          ]
        },
        {
          name: "Artificial Intelligence",
          value: 5500000,
          children: [
            { name: "AI Model Rankings", value: 3200000 },
            { name: "AI Milestones", value: 2300000 }
          ]
        },
        {
          name: "Space",
          value: 1900000,
          children: [
            { name: "Space Mission", value: 1200000 },
            { name: "Starship", value: 700000 }
          ]
        },
        {
          name: "Health",
          value: 1100000,
          children: [
            { name: "Disease", value: 620000 },
            { name: "Measles", value: 480000 }
          ]
        }
      ]
    },
    {
      name: "Economics",
      value: 13400000,
      color: "#e3f2fd",
      children: [
        {
          name: "Fed Policy",
          value: 6200000,
          children: [
            { name: "Interest Rates", value: 3800000 },
            { name: "FOMC", value: 2400000 }
          ]
        },
        {
          name: "Inflation",
          value: 4100000,
          children: [
            { name: "CPI", value: 2600000 },
            { name: "PCE", value: 1500000 }
          ]
        },
        {
          name: "Employment",
          value: 3100000,
          children: [
            { name: "Jobs Report", value: 1800000 },
            { name: "Unemployment", value: 1300000 }
          ]
        }
      ]
    }
  ]
};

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

// Volume data (alternative metric)
const MARKET_VOLUME_DATA = {
  name: "All Markets",
  children: [
    {
      name: "Politics",
      value: 485100000,
      color: "#c8e6c9",
      children: MARKET_CATEGORIES_DATA.children[0].children.map(c => ({
        ...c,
        value: Math.round(c.value * 1.5),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 1.5) }))
      }))
    },
    {
      name: "Sports",
      value: 387750000,
      color: "#c8e6c9",
      children: MARKET_CATEGORIES_DATA.children[1].children.map(c => ({
        ...c,
        value: Math.round(c.value * 1.5),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 1.5) }))
      }))
    },
    {
      name: "Crypto",
      value: 85350000,
      color: "#e0e0e0",
      children: MARKET_CATEGORIES_DATA.children[2].children.map(c => ({
        ...c,
        value: Math.round(c.value * 1.5),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 1.5) }))
      }))
    },
    {
      name: "Culture",
      value: 55950000,
      color: "#fff9c4",
      children: MARKET_CATEGORIES_DATA.children[3].children.map(c => ({
        ...c,
        value: Math.round(c.value * 1.5),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 1.5) }))
      }))
    },
    {
      name: "STEM",
      value: 21600000,
      color: "#fff9c4",
      children: MARKET_CATEGORIES_DATA.children[4].children.map(c => ({
        ...c,
        value: Math.round(c.value * 1.5),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 1.5) }))
      }))
    },
    {
      name: "Economics",
      value: 20100000,
      color: "#e3f2fd",
      children: MARKET_CATEGORIES_DATA.children[5].children.map(c => ({
        ...c,
        value: Math.round(c.value * 1.5),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 1.5) }))
      }))
    }
  ]
};

// Platform-specific data
const PLATFORM_DATA = {
  kalshi: {
    name: "All Markets",
    children: MARKET_CATEGORIES_DATA.children.map(cat => ({
      ...cat,
      value: Math.round(cat.value * 0.45),
      children: cat.children?.map(c => ({
        ...c,
        value: Math.round(c.value * 0.45),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 0.45) }))
      }))
    }))
  },
  polymarket: {
    name: "All Markets",
    children: MARKET_CATEGORIES_DATA.children.map(cat => ({
      ...cat,
      value: Math.round(cat.value * 0.55),
      children: cat.children?.map(c => ({
        ...c,
        value: Math.round(c.value * 0.55),
        children: c.children?.map(sc => ({ ...sc, value: Math.round(sc.value * 0.55) }))
      }))
    }))
  }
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
window.MARKET_CATEGORIES_DATA = MARKET_CATEGORIES_DATA;
window.MARKET_VOLUME_DATA = MARKET_VOLUME_DATA;
window.MARKET_HISTORY_DATA = MARKET_HISTORY_DATA;
window.PLATFORM_DATA = PLATFORM_DATA;
window.CATEGORY_COLORS = CATEGORY_COLORS;
window.getCategoryColor = getCategoryColor;
window.calculateTotal = calculateTotal;
