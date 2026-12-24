import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowRight, Link2, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { demoApi, getErrorMessage } from '@/lib/api'
import { MAX_BASKET, builderPath, parseTickers } from '@/lib/basket'
import { useAuthStore } from '@/store/authStore'
import { cn, formatCurrency, formatDate, formatPercent } from '@/lib/utils'

const INDEX = '#2563eb'
const BENCHMARK = '#737373'

const signed = (value: number | null) =>
  value === null ? '–' : `${value > 0 ? '+' : ''}${formatPercent(value)}`

/**
 * A real backtest a visitor can run before signing up: three examples, or their
 * own tickers. Their basket lives in the URL, so a result can be shared, and it
 * follows them through sign-up into the builder.
 *
 * Renders nothing if examples cannot be loaded: a broken chart is worse than none.
 */
export function LiveExample() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated)
  const [searchParams, setSearchParams] = useSearchParams()
  const own = parseTickers(searchParams.get('tickers') ?? '').slice(0, MAX_BASKET)
  const [text, setText] = useState(own.join(', '))
  const [inputError, setInputError] = useState<string>()
  const [selected, setSelected] = useState<string>()
  const list = useQuery({ queryKey: ['demo'], queryFn: demoApi.list, staleTime: Infinity })
  const id = own.length ? own.join(',') : selected ?? list.data?.[0]?.id
  const example = useQuery({
    queryKey: ['demo', own.length ? 'own' : 'example', id],
    queryFn: () => (own.length ? demoApi.backtest(own) : demoApi.get(id!)),
    retry: false,
    enabled: !!id,
    staleTime: Infinity,
    // Keep the last chart up while the next one loads, so the page does not jump.
    placeholderData: (previous) => previous,
  })

  const setBasket = (tickers: string[]) =>
    setSearchParams(tickers.length ? { tickers: tickers.join(',') } : {}, { replace: true, preventScrollReset: true })

  const test = (e: React.FormEvent) => {
    e.preventDefault()
    const tickers = parseTickers(text)
    if (!tickers.length) return setInputError('Enter at least one ticker, such as AAPL.')
    if (tickers.length > MAX_BASKET) return setInputError(`Up to ${MAX_BASKET} companies here. Sign up to use more.`)
    setInputError(undefined)
    setBasket(tickers)
  }

  if (!own.length && (list.isError || (example.isError && !selected))) return null

  const data = example.data
  const failed = example.isError
  const keep = data ? builderPath(data.members.map((m) => m.ticker), data.name) : '/indices/new'
  const copyLink = () =>
    navigator.clipboard.writeText(window.location.href).then(
      () => toast.success('Link copied'),
      () => toast.error('Could not copy the link. Copy it from the address bar.')
    )
  return (
    <section aria-label="Example backtest" className="mx-auto max-w-5xl px-4 sm:px-6">
      <div className="rounded-xl border bg-card p-5 text-left shadow-sm sm:p-6">
        <form onSubmit={test}>
          <label htmlFor="own-tickers" className="text-lg font-semibold">
            Test your own index
          </label>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row">
            <input
              id="own-tickers"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="AAPL, MSFT, NVDA"
              autoComplete="off"
              autoCapitalize="characters"
              spellCheck={false}
              aria-describedby="own-tickers-help"
              className="h-11 w-full rounded-lg sm:w-auto sm:min-w-0 sm:flex-1 border bg-background px-3 text-base focus:outline-none focus:ring-2 focus:ring-primary"
            />
            <Button type="submit" className="h-11 px-6" disabled={!!own.length && example.isFetching}>
              {!!own.length && example.isFetching ? <Loader2 className="h-4 w-4 animate-spin" aria-label="Testing" /> : 'Run backtest'}
            </Button>
          </div>
          <p id="own-tickers-help" role={inputError ? 'alert' : undefined} className={cn('mt-1.5 text-sm', inputError ? 'text-destructive' : 'text-muted-foreground')}>
            {inputError ?? `Up to ${MAX_BASKET} tickers. Five years against the S&P 500, no account needed.`}
          </p>
        </form>

        <div className="mt-5 flex flex-wrap items-center gap-2 border-t pt-5">
          <span className="mr-1 text-sm text-muted-foreground">Or see an example:</span>
          {list.data?.map((e) => (
            <button
              key={e.id}
              onClick={() => {
                setSelected(e.id)
                setText('')
                setInputError(undefined)
                setBasket([])
              }}
              aria-pressed={e.id === id}
              className={cn(
                'rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors',
                e.id === id ? 'border-foreground bg-foreground text-background' : 'text-muted-foreground hover:text-foreground'
              )}
            >
              {e.name}
            </button>
          ))}
        </div>

        {!data || failed ? (
          <div role={failed ? 'alert' : 'status'} className={cn('flex items-center justify-center px-4 text-center text-sm text-muted-foreground', failed ? 'h-32' : 'h-[26rem]')}>
            {failed
              ? own.length
                ? getErrorMessage(example.error, 'Could not run this backtest.')
                : "This example isn't available right now. Try another one."
              : 'Running the backtest…'}
          </div>
        ) : (
          <div className={cn('transition-opacity', example.isPlaceholderData && 'opacity-40')}>
            <p className="mt-4 text-sm text-muted-foreground">
              {data.rules}. {formatDate(`${data.start_date}T00:00:00`)} to {formatDate(`${data.end_date}T00:00:00`)}.
            </p>
            <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat label={data.name} value={signed(data.stats.total_return)} color={INDEX} />
              <Stat label="S&P 500" value={signed(data.stats.benchmark_total_return)} color={BENCHMARK} />
              <Stat label="Largest fall" value={signed(data.stats.max_drawdown)} />
              <Stat label="Volatility" value={data.stats.volatility === null ? '–' : formatPercent(data.stats.volatility)} />
            </dl>
            <div className="mt-4 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.series} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="#e5e5e5" vertical={false} />
                  <XAxis
                    dataKey="date"
                    minTickGap={72}
                    tick={{ fontSize: 12, fill: BENCHMARK }}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(d: string) => new Date(`${d}T00:00:00`).toLocaleDateString('en-US', { month: 'short', year: 'numeric' })}
                  />
                  <YAxis
                    width={44}
                    domain={[0, 'auto']}
                    tick={{ fontSize: 12, fill: BENCHMARK }}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(v: number) => `$${Math.round(v / 1000)}k`}
                  />
                  <Tooltip
                    labelFormatter={(d: string) => formatDate(`${d}T00:00:00`)}
                    formatter={(v: number, name: string) => [formatCurrency(v), name]}
                    contentStyle={{ borderRadius: 8, fontSize: 13 }}
                  />
                  <Line dataKey="benchmark" name="S&P 500" stroke={BENCHMARK} strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Line dataKey="value" name={data.name} stroke={INDEX} strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-4 flex flex-col gap-3 rounded-lg bg-muted/60 p-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm">
                <span className="font-medium">Want to keep this index?</span> Save it, change the rules and share a
                live page. Free, no card needed.
              </p>
              <div className="flex flex-shrink-0 flex-wrap gap-2">
                {own.length > 0 && (
                  <Button variant="outline" onClick={copyLink} className="gap-2">
                    <Link2 className="h-4 w-4" /> Copy link
                  </Button>
                )}
                <Button asChild className="gap-2">
                  <Link to={isAuthenticated ? keep : `/register?redirect=${encodeURIComponent(keep)}`}>
                    Save this index <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
              </div>
            </div>
            {Object.keys(data.joined_later ?? {}).length > 0 && (
              <p className="mt-3 text-sm text-muted-foreground">
                {Object.entries(data.joined_later)
                  .map(([ticker, day]) => `${ticker} joins in ${new Date(`${day}T00:00:00`).toLocaleDateString('en-US', { month: 'short', year: 'numeric' })}`)
                  .join(', ')}
                , when trading began.
              </p>
            )}
            <p className="mt-3 text-xs text-muted-foreground">
              Growth of {formatCurrency(data.initial_value)}, hypothetical, after {data.transaction_cost_bps} bps trading
              costs. {data.caveat} Not investment advice.
            </p>
          </div>
        )}
      </div>
    </section>
  )
}

function Stat({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div>
      <dt className="flex items-center gap-2 text-sm text-muted-foreground">
        {color && <span className="h-2 w-2 rounded-full" style={{ background: color }} />}
        {label}
      </dt>
      <dd className="mt-0.5 text-2xl font-semibold tabular-nums">{value}</dd>
    </div>
  )
}
