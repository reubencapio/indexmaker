import type { IndexTemplate } from '../../types'

/**
 * Multi-factor configurations for testing the script generator. They are not
 * offered as templates: the online builder ranks by size only, so an index saved
 * from one of these would not follow its own description.
 */
export const multiFactorTemplates: IndexTemplate[] = [
  {
    id: 'subscription-economy',
    name: 'Subscription Economy Index',
    description: 'Multi-factor index targeting subscription-based business models with scoring on FCF, revenue growth, R&D intensity, and profitability.',
    category: 'thematic',
    icon: '🔄',
    config: {
      basics: {
        name: 'Subscription Economy Performance Index',
        identifier: 'SUBSEC',
        description: 'Companies with subscription-based recurring revenue models',
        currency: 'USD',
        baseDate: new Date().toISOString().split('T')[0],
        baseValue: 1000,
      },
      universe: {
        assetClass: 'equities',
        countries: ['US', 'CA', 'GB', 'DE', 'FR', 'CH', 'NL', 'SE'],
        excludeCountries: [],
        sectors: ['technology', 'communication_services', 'healthcare', 'consumer_discretionary'],
        excludeSectors: ['financials', 'energy', 'utilities', 'real_estate'],
        minMarketCap: 1_000_000_000,
        minAdtv: 5_000_000,
      },
      selection: {
        method: 'multi_factor',
        topN: 40,
        compositeScoring: true,
        // Theme filtering done via OpenBB business descriptions - no hardcoded keywords needed
        factors: [
          {
            id: 'fcf_mcap',
            name: 'FCF / Market Cap',
            field: 'fcfYield',
            weight: 25,
            direction: 'desc',
            scoreRanges: [
              { min: 15, max: null, score: 5 },
              { min: 10, max: 15, score: 4 },
              { min: 5, max: 10, score: 3 },
              { min: 0, max: 5, score: 2 },
              { min: null, max: 0, score: 1 },
            ],
          },
          {
            id: 'rev_growth',
            name: 'Revenue Growth (3Y CAGR)',
            field: 'revenueGrowth3Y',
            weight: 25,
            direction: 'desc',
            scoreRanges: [
              { min: 30, max: null, score: 5 },
              { min: 20, max: 30, score: 4 },
              { min: 10, max: 20, score: 3 },
              { min: 0, max: 10, score: 2 },
              { min: null, max: 0, score: 1 },
            ],
          },
          {
            id: 'rd_sales',
            name: 'R&D / Sales',
            field: 'rdToSales',
            weight: 25,
            direction: 'desc',
            scoreRanges: [
              { min: 20, max: null, score: 5 },
              { min: 15, max: 20, score: 4 },
              { min: 10, max: 15, score: 3 },
              { min: 5, max: 10, score: 2 },
              { min: null, max: 5, score: 1 },
            ],
          },
          {
            id: 'gpm',
            name: 'Gross Profit Margin',
            field: 'grossMargin',
            weight: 25,
            direction: 'desc',
            scoreRanges: [
              { min: 70, max: null, score: 5 },
              { min: 60, max: 70, score: 4 },
              { min: 50, max: 60, score: 3 },
              { min: 40, max: 50, score: 2 },
              { min: null, max: 40, score: 1 },
            ],
          },
        ],
        sectorCaps: {
          technology: 8,
          communication_services: 8,
          healthcare: 8,
          consumer_discretionary: 8,
        },
        bufferRules: {
          addThreshold: 35,
          removeThreshold: 50,
        },
      },
      weighting: {
        method: 'equal',
      },
      rebalancing: {
        frequency: 'semi_annual',
      },
      validation: {
        minComponents: 30,
        maxComponents: 50,
        maxSectorWeight: 0.30,
      },
    },
  },
  {
    id: 'quality-growth',
    name: 'Quality Growth',
    description: 'Companies with high profitability metrics, strong balance sheets, and consistent earnings growth.',
    category: 'factor',
    icon: '💎',
    config: {
      basics: {
        name: 'Quality Growth Index',
        identifier: 'QGROW',
        description: 'High-quality companies with growth characteristics',
        currency: 'USD',
        baseDate: new Date().toISOString().split('T')[0],
        baseValue: 1000,
      },
      universe: {
        assetClass: 'equities',
        countries: ['US'],
        excludeCountries: [],
        sectors: [],
        excludeSectors: ['financials', 'real_estate'],
        minMarketCap: 5_000_000_000,
        minAdtv: 10_000_000,
      },
      selection: {
        method: 'multi_factor',
        topN: 50,
        compositeScoring: true,
        factors: [
          { id: 'roe', name: 'Return on Equity', field: 'roe', weight: 30, direction: 'desc' },
          { id: 'earnings_growth', name: 'Earnings Growth', field: 'earningsGrowth', weight: 30, direction: 'desc' },
          { id: 'debt_equity', name: 'Debt/Equity (lower is better)', field: 'debtToEquity', weight: 20, direction: 'asc' },
          { id: 'fcf_yield', name: 'FCF Yield', field: 'fcfYield', weight: 20, direction: 'desc' },
        ],
      },
      weighting: {
        method: 'market_cap',
        maxWeight: 0.05,
      },
      rebalancing: {
        frequency: 'quarterly',
      },
    },
  },
]
