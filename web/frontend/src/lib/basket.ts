import type { IndexConfiguration } from '@/types'

export const MAX_BASKET = 10

/** Tickers from free text: commas, spaces or new lines, in any case. */
export const parseTickers = (text: string): string[] => [
  ...new Set(
    text
      .toUpperCase()
      .split(/[\s,;]+/)
      .filter((t) => /^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(t))
  ),
]

/** Where the builder opens with these companies filled in, ready to save. */
export const builderPath = (tickers: string[], name: string) =>
  `/indices/new?${new URLSearchParams({ tickers: tickers.join(','), name })}`

/** Builder settings for a basket a visitor tested before signing up. */
export function basketConfig(tickers: string[], name: string): IndexConfiguration {
  const label = name.trim().slice(0, 100) || tickers.join(', ')
  const identifier = (/^[A-Za-z0-9]{2,20}$/.test(label) ? label : tickers.slice(0, 3).join('_'))
    .toUpperCase()
    .replace(/[^A-Z0-9_]/g, '_')
    .slice(0, 20)
  return {
    basics: {
      name: label.length < 3 ? `${label} index` : label,
      identifier: identifier.length < 2 ? `${identifier}_INDEX` : identifier,
      description: `${tickers.length} ${tickers.length === 1 ? 'company' : 'companies'}, equal weighted`,
      currency: 'USD',
      baseDate: new Date().toISOString().split('T')[0],
      baseValue: 1000,
    },
    universe: { assetClass: 'equities', countries: [], excludeCountries: [], sectors: [], excludeSectors: [], tickers },
    selection: {
      method: 'top_n',
      topN: tickers.length,
      factors: [{ id: 'mcap', name: 'Market Cap', field: 'marketCap', weight: 100, direction: 'desc' }],
    },
    weighting: { method: 'equal' },
    rebalancing: { frequency: 'quarterly' },
  }
}
