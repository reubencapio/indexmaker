import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { demoApi, type DemoResult } from '@/lib/api'
import { LiveExample } from './LiveExample'

// jsdom has no layout, so the chart itself cannot render here.
vi.mock('recharts', async (original) => ({
  ...(await original<typeof import('recharts')>()),
  ResponsiveContainer: () => null,
}))

beforeEach(() => {
  vi.restoreAllMocks()
})

const result: DemoResult = {
  id: 'faang', name: 'FAANG', rules: 'Five', benchmark: 'SPY',
  start_date: '2021-01-04', end_date: '2026-01-02', initial_value: 10000, members: [],
  series: [{ date: '2021-01-04', value: 10000, benchmark: 10000 }],
  stats: { total_return: 0.5, benchmark_total_return: 0.4, annualized_return: 0.1, volatility: 0.2, max_drawdown: -0.3 },
  transaction_cost_bps: 10, joined_later: {}, caveat: 'Chosen with hindsight.',
}

const show = (url = '/') =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[url]}>
        <LiveExample />
      </MemoryRouter>
    </QueryClientProvider>
  )

it('shows the result with its caveat', async () => {
  vi.spyOn(demoApi, 'list').mockResolvedValue([{ id: 'faang', name: 'FAANG', rules: 'Five', count: 5 }])
  vi.spyOn(demoApi, 'get').mockResolvedValue(result)
  show()
  expect(await screen.findByText(/Chosen with hindsight/)).toBeInTheDocument()
  expect(screen.getByText('+50.00%')).toBeInTheDocument()
})

it('disappears when examples cannot be loaded', async () => {
  vi.spyOn(demoApi, 'list').mockRejectedValue(new Error('down'))
  const { container } = show()
  await waitFor(() => expect(container).toBeEmptyDOMElement())
})

it("tests the visitor's own tickers and carries them into sign-up", async () => {
  vi.spyOn(demoApi, 'list').mockResolvedValue([{ id: 'faang', name: 'FAANG', rules: 'Five', count: 5 }])
  vi.spyOn(demoApi, 'get').mockResolvedValue(result)
  const members = ['AAPL', 'KO'].map((ticker) => ({ ticker, name: ticker, weight: 0.5 }))
  const backtest = vi.spyOn(demoApi, 'backtest').mockResolvedValue({ ...result, id: 'custom', name: 'AAPL and KO', members })
  show()
  await userEvent.type(await screen.findByLabelText('Test your own index'), 'aapl ko{Enter}')
  await waitFor(() => expect(backtest).toHaveBeenCalledWith(['AAPL', 'KO']))
  await waitFor(() =>
    expect(decodeURIComponent(screen.getByRole('link', { name: /Save this index/ }).getAttribute('href')!)).toContain(
      '/indices/new?tickers=AAPL%2CKO&name=AAPL+and+KO'
    )
  )
})

it('keeps the input when a shared basket cannot be tested', async () => {
  vi.spyOn(demoApi, 'list').mockRejectedValue(new Error('down'))
  vi.spyOn(demoApi, 'backtest').mockRejectedValue(new Error('down'))
  show('/?tickers=NOPE')
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.getByLabelText('Test your own index')).toHaveValue('NOPE')
})
