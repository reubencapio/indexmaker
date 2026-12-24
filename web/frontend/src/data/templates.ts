import { IndexTemplate, FactorConfig } from '../types'

const today = () => new Date().toISOString().split('T')[0]

const BY_SIZE: FactorConfig = {
  id: 'mcap',
  name: 'Market Cap',
  field: 'marketCap',
  weight: 100,
  direction: 'desc',
}

/**
 * Starting points for the builder. Only rules the server applies belong here
 * (see `unappliedRules`): a template that promises more than it does is the first
 * thing a new customer sees go wrong.
 */
export const indexTemplates: IndexTemplate[] = [
  {
    id: 'us-large-cap',
    name: 'US Large Cap 50',
    description: 'The 50 largest US-listed companies by market cap, with no single company above 5%.',
    category: 'geographic',
    icon: '🇺🇸',
    config: {
      basics: {
        name: 'US Large Cap 50',
        identifier: 'USLC50',
        description: 'The 50 largest US companies, capped at 5% each',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['US'], sectors: [], minMarketCap: 5_000_000_000 },
      selection: { method: 'top_n', topN: 50, factors: [BY_SIZE] },
      weighting: { method: 'market_cap', maxWeight: 0.05 },
      rebalancing: { frequency: 'quarterly' },
    },
  },
  {
    id: 'us-high-dividend',
    name: 'US High Dividend',
    description: 'US companies worth over $10 billion that yield 3% or more, equally weighted.',
    category: 'factor',
    icon: '💰',
    config: {
      basics: {
        name: 'US High Dividend',
        identifier: 'USDIV',
        description: 'Large US companies yielding at least 3%, equal weighted',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['US'], sectors: [], minMarketCap: 10_000_000_000 },
      selection: { method: 'top_n', topN: 40, factors: [BY_SIZE] },
      weighting: { method: 'equal' },
      rebalancing: { frequency: 'quarterly' },
      customRules: { min_dividend_yield: 0.03 },
    },
  },
  {
    id: 'faang-index',
    name: 'FAANG',
    description: 'Meta, Apple, Amazon, Netflix and Alphabet, equally weighted.',
    category: 'thematic',
    icon: '📱',
    config: {
      basics: {
        name: 'FAANG',
        identifier: 'FAANG',
        description: 'Five large US technology companies, equal weighted',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['US'], sectors: [], tickers: ['META', 'AAPL', 'AMZN', 'NFLX', 'GOOGL'] },
      selection: { method: 'top_n', topN: 5, factors: [BY_SIZE] },
      weighting: { method: 'equal' },
      rebalancing: { frequency: 'quarterly' },
    },
  },
  {
    id: 'subscription-software',
    name: 'Subscription Software',
    description: 'US technology and communication companies whose business descriptions mention subscriptions, equally weighted.',
    category: 'thematic',
    icon: '🔄',
    config: {
      basics: {
        name: 'Subscription Software',
        identifier: 'SUBSOFT',
        description: 'US companies built on subscription revenue, equal weighted',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['US'], sectors: ['technology', 'communication_services'], minMarketCap: 5_000_000_000 },
      selection: { method: 'top_n', topN: 40, factors: [BY_SIZE], themeKeywords: ['subscription', 'software-as-a-service'] },
      weighting: { method: 'equal' },
      rebalancing: { frequency: 'semi_annual' },
    },
  },
  {
    id: 'us-mid-cap',
    name: 'US Mid Cap 100',
    description: 'The 100 largest US companies worth between $2 billion and $10 billion.',
    category: 'geographic',
    icon: '🏙️',
    config: {
      basics: {
        name: 'US Mid Cap 100',
        identifier: 'USMC100',
        description: 'US companies between $2 billion and $10 billion',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['US'], sectors: [], minMarketCap: 2_000_000_000, maxMarketCap: 10_000_000_000 },
      selection: { method: 'top_n', topN: 100, factors: [BY_SIZE] },
      weighting: { method: 'market_cap' },
      rebalancing: { frequency: 'quarterly' },
    },
  },
  {
    id: 'developed-europe',
    name: 'Developed Europe 100',
    description: 'The 100 largest companies across eight European markets, measured in euros.',
    category: 'geographic',
    icon: '🇪🇺',
    config: {
      basics: {
        name: 'Developed Europe 100',
        identifier: 'EU100',
        description: 'The 100 largest companies in eight European markets',
        currency: 'EUR',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['GB', 'DE', 'FR', 'CH', 'NL', 'SE', 'IT', 'ES'], sectors: [], minMarketCap: 10_000_000_000 },
      selection: { method: 'top_n', topN: 100, factors: [BY_SIZE] },
      weighting: { method: 'market_cap', maxWeight: 0.05 },
      rebalancing: { frequency: 'quarterly' },
    },
  },
  {
    id: 'emerging-markets',
    name: 'Emerging Markets 50',
    description: 'The 50 largest companies listed in mainland China, India, Korea, Taiwan and South Africa.',
    category: 'geographic',
    icon: '🌍',
    config: {
      basics: {
        name: 'Emerging Markets 50',
        identifier: 'EM50',
        description: 'The 50 largest companies in five emerging markets',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: { assetClass: 'equities', excludeCountries: [], excludeSectors: [], countries: ['CN', 'IN', 'KR', 'TW', 'ZA'], sectors: [], minMarketCap: 10_000_000_000 },
      selection: { method: 'top_n', topN: 50, factors: [BY_SIZE] },
      weighting: { method: 'market_cap', maxWeight: 0.1 },
      rebalancing: { frequency: 'quarterly' },
    },
  },
  {
    id: 'blank',
    name: 'Start from Scratch',
    description: 'Choose the markets, sectors, size limits and weighting yourself.',
    category: 'custom',
    icon: '✨',
    config: {
      basics: {
        name: '',
        identifier: '',
        description: '',
        currency: 'USD',
        baseDate: today(),
        baseValue: 1000,
      },
      universe: {
        assetClass: 'equities',
        countries: ['US'],
        excludeCountries: [],
        sectors: [],
        excludeSectors: [],
        minMarketCap: 1_000_000_000,
      },
      selection: { method: 'top_n', topN: 50, factors: [] },
      weighting: { method: 'equal' },
      rebalancing: { frequency: 'quarterly' },
    },
  },
]

export const getTemplateById = (id: string): IndexTemplate | undefined => {
  return indexTemplates.find(t => t.id === id)
}

export const getTemplatesByCategory = (category: string): IndexTemplate[] => {
  return indexTemplates.filter(t => t.category === category)
}
