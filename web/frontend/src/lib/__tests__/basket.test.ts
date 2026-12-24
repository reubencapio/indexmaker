import { describe, expect, it } from 'vitest'
import { basketConfig, parseTickers } from '../basket'
import { configProblem, toBuildRequest, unappliedRules } from '../buildRules'

it('reads tickers however they are typed', () => {
  expect(parseTickers('aapl, msft\nasml.as;AAPL  <b>')).toEqual(['AAPL', 'MSFT', 'ASML.AS'])
})

describe('a tested basket opens in the builder ready to save', () => {
  it.each([
    [['AAPL', 'ASML.AS'], 'AAPL and ASML.AS'],
    [['T'], 'T'],
    [['F'], ''],
    [['META', 'AAPL'], 'FAANG'],
  ])('%j named "%s"', (tickers, name) => {
    const config = basketConfig(tickers, name)
    expect(configProblem(config)).toBeNull()
    expect(unappliedRules(config)).toEqual([])
    expect(toBuildRequest(config).tickers).toEqual(tickers)
  })
})
