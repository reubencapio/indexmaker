import { COUNTRIES, SECTORS, type IndexConfiguration } from '@/types'
import type { BuildIndexRequest } from '@/lib/api'

/** The engine searches one market when none is chosen, not the whole world. */
export const DEFAULT_COUNTRY = 'US'

const WEIGHTING: Partial<Record<IndexConfiguration['weighting']['method'], string>> = {
  equal: 'equal_weight',
  market_cap: 'market_cap',
  free_float_market_cap: 'free_float_market_cap',
}

/** The builder's settings as the rules the server builds from. */
export function toBuildRequest(config: IndexConfiguration): BuildIndexRequest {
  const { basics, universe, selection, weighting, rebalancing } = config
  const countries = universe.countries.length
    ? universe.countries
    : universe.excludeCountries.length
      ? Object.keys(COUNTRIES).filter((code) => !universe.excludeCountries.includes(code))
      : [DEFAULT_COUNTRY]

  return {
    name: basics.name.trim(),
    identifier: basics.identifier.trim(),
    description: basics.description || undefined,
    currency: basics.currency,
    base_date: basics.baseDate,
    base_value: basics.baseValue,
    tickers: universe.tickers?.length ? universe.tickers : undefined,
    countries,
    sectors: universe.sectors.length ? universe.sectors : undefined,
    exclude_sectors: universe.excludeSectors.length ? universe.excludeSectors : undefined,
    exclude_tickers: universe.excludeTickers?.length ? universe.excludeTickers : undefined,
    min_market_cap: universe.minMarketCap,
    max_market_cap: universe.maxMarketCap,
    // The engine takes at most 500 members.
    max_components: selection.method === 'all' ? 500 : Math.min(selection.topN || 100, 500),
    theme_keywords: selection.themeKeywords?.length ? selection.themeKeywords : undefined,
    weighting_method: WEIGHTING[weighting.method] ?? 'equal_weight',
    max_weight: weighting.maxWeight || undefined,
    rebalance_frequency: rebalancing.frequency,
    custom_rules: config.customRules as Record<string, unknown> | undefined,
  }
}

/**
 * Settings the builder offers that the server does not apply.
 *
 * They do reach the exported Python script. Saying so beats saving an index that
 * silently ignores what was asked for.
 */
export function unappliedRules(config: IndexConfiguration): string[] {
  const { universe, selection, weighting, rebalancing } = config
  const rules: string[] = []
  if (!['equities', 'EQUITIES'].includes(universe.assetClass)) rules.push('asset classes other than equities')
  if (universe.minAdtv) rules.push('minimum trading volume')
  if (universe.minFreeFloat) rules.push('minimum free float')
  if (selection.factors.some((f) => !['marketCap', 'freeFloatMarketCap'].includes(f.field)))
    rules.push('ranking by factors other than size')
  if (selection.sectorCaps && Object.keys(selection.sectorCaps).length) rules.push('sector limits')
  if (selection.bufferRules?.addThreshold || selection.bufferRules?.removeThreshold) rules.push('buffer rules')
  if (!WEIGHTING[weighting.method]) rules.push(`${weighting.method} weighting (equal weight is used)`)
  if (weighting.minWeight) rules.push('minimum weight')
  if (weighting.method === 'equal' && weighting.maxWeight) rules.push('a weight cap on an equal-weight index')
  if (['daily', 'weekly'].includes(rebalancing.frequency)) rules.push(`${rebalancing.frequency} rebalancing`)
  return rules
}

/** Why the index cannot be saved yet, or null if it can. */
export function configProblem(config: IndexConfiguration): string | null {
  if (config.basics.name.trim().length < 3) return 'Give the index a name of at least 3 characters.'
  if (!/^[A-Z0-9_]{2,50}$/.test(config.basics.identifier.trim()))
    return 'The identifier needs at least 2 characters, using only letters, numbers and underscores.'
  if (['daily', 'weekly'].includes(config.rebalancing.frequency))
    return 'Choose monthly, quarterly, semi-annual or annual rebalancing.'
  return null
}

/** Codes the builder's pickers use, from the full names a built index stores. */
export const countryCodes = (names: string[] | null | undefined): string[] =>
  (names ?? []).map((n) => Object.values(COUNTRIES).find((c) => c.name === n)?.code ?? n)

export const sectorIds = (names: string[] | null | undefined): string[] =>
  (names ?? []).map((n) => {
    const wanted = n.toLowerCase().replace(/[ _]/g, '')
    return SECTORS.find((s) => s.id.replace(/_/g, '') === wanted)?.id ?? n
  })
