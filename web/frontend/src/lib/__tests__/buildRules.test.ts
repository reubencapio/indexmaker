import { describe, expect, it } from 'vitest'
import { indexTemplates } from '../../data/templates'
import type { IndexConfiguration } from '../../types'
import { configProblem, countryCodes, sectorIds, toBuildRequest, unappliedRules } from '../buildRules'
import { multiFactorTemplates } from './multiFactorTemplates'

const template = (id: string) => indexTemplates.find((t) => t.id === id)!.config as IndexConfiguration

describe('templates', () => {
  // A template must do what it says: nothing in it may be dropped on save.
  it.each(indexTemplates.filter((t) => t.id !== 'blank').map((t) => [t.id]))('%s is fully applied', (id) => {
    expect(unappliedRules(template(id))).toEqual([])
    expect(configProblem(template(id))).toBeNull()
  })

  it('FAANG names its five companies', () => {
    expect(toBuildRequest(template('faang-index')).tickers).toEqual(['META', 'AAPL', 'AMZN', 'NFLX', 'GOOGL'])
  })

  it('the dividend template sends its yield rule', () => {
    expect(toBuildRequest(template('us-high-dividend')).custom_rules).toEqual({ min_dividend_yield: 0.03 })
  })
})

describe('toBuildRequest', () => {
  const base = template('us-large-cap')
  const withUniverse = (u: Partial<IndexConfiguration['universe']>) =>
    toBuildRequest({ ...base, universe: { ...base.universe, ...u } })

  it('sends exclusions and size limits', () => {
    const rules = withUniverse({ excludeSectors: ['energy'], maxMarketCap: 9e9 })
    expect(rules.exclude_sectors).toEqual(['energy'])
    expect(rules.max_market_cap).toBe(9e9)
  })

  it('turns excluded countries into the remaining ones', () => {
    const { countries } = withUniverse({ countries: [], excludeCountries: ['CN'] })
    expect(countries).toContain('US')
    expect(countries).not.toContain('CN')
  })

  it('keeps the weight cap', () => {
    expect(toBuildRequest(base).max_weight).toBe(0.05)
  })
})

it('names settings the server ignores', () => {
  expect(unappliedRules(multiFactorTemplates[0].config as IndexConfiguration)).toContain(
    'ranking by factors other than size'
  )
})

it('rejects a config the server would refuse', () => {
  const base = template('us-large-cap')
  expect(configProblem({ ...base, basics: { ...base.basics, identifier: 'X' } })).toMatch(/identifier/)
})

it('reads stored names back as picker codes', () => {
  expect(countryCodes(['United States', 'US'])).toEqual(['US', 'US'])
  expect(sectorIds(['Communication Services', 'technology'])).toEqual(['communication_services', 'technology'])
})
